"""Synthetic tests. Normal test discovery never opens a real Keychain item."""

import contextlib
import ctypes as C
import io
import os
import sys
import tempfile
import unittest
from unittest.mock import patch

import secret_store


class MemoryBackend:
    def __init__(self):
        self.values = {}
        self.additions = 0

    def get(self, service, account):
        return self.values.get((service, account))

    def add(self, service, account, value):
        self.additions += 1
        if (service, account) in self.values:
            return False
        self.values[service, account] = value
        return True


class KeychainStoreTests(unittest.TestCase):
    def setUp(self):
        self.backend = MemoryBackend()
        self.store = secret_store.KeychainStore(_backend=self.backend)

    def test_missing_then_create_and_confirm_without_replacing(self):
        self.assertIsNone(self.store.get("test-service"))
        self.store.put("test-service", "synthetic-key")
        self.assertEqual(self.store.get("test-service"), "synthetic-key")
        self.store.put("test-service", "synthetic-key")
        self.assertEqual(self.backend.additions, 1)

    def test_different_existing_value_is_not_overwritten_or_exposed(self):
        self.store.put("test-service", "synthetic-original")
        with self.assertRaises(secret_store.StoreError) as error:
            self.store.put("test-service", "synthetic-replacement")
        self.assertEqual(str(error.exception), secret_store._CONFLICT)
        self.assertEqual(self.store.get("test-service"), "synthetic-original")
        self.assertNotIn("synthetic", str(error.exception))

    def test_custom_account_and_exact_unicode_value(self):
        self.store.put("test-service", " synthetic-\u03c0 ", "other-account")
        self.assertEqual(self.store.get("test-service", "other-account"), " synthetic-\u03c0 ")
        self.assertIsNone(self.store.get("test-service"))

    def test_invalid_input_fails_before_storage(self):
        for value in ("", "has\x00null", "has\nnewline", "has\rreturn", "\ud800"):
            with self.subTest(value=repr(value)), self.assertRaises(secret_store.StoreError):
                self.store.put("test-service", value)
        for reference in ("", "has\x00null", "\ud800"):
            with self.subTest(reference=repr(reference)), self.assertRaises(secret_store.StoreError):
                self.store.put(reference, "synthetic-key")
        self.assertEqual(self.backend.additions, 0)

    def test_invalid_stored_bytes_are_not_disclosed(self):
        self.backend.values[("test-service", "infra-mode")] = b"synthetic-\xff"
        with self.assertRaises(secret_store.StoreError) as error:
            self.store.get("test-service")
        self.assertEqual(str(error.exception), secret_store._VALUE)

    def test_concurrent_duplicate_equal_is_confirmed_and_different_rejected(self):
        for winner in (b"synthetic-key", b"synthetic-other"):
            with self.subTest(winner=winner):
                backend = MemoryBackend()
                store = secret_store.KeychainStore(_backend=backend)

                def race(service, account, value):
                    backend.values[(service, account)] = winner
                    return False

                with patch.object(backend, "add", side_effect=race):
                    if winner == b"synthetic-key":
                        store.put("test-service", "synthetic-key")
                    else:
                        with self.assertRaises(secret_store.StoreError):
                            store.put("test-service", "synthetic-key")
                self.assertEqual(backend.values[("test-service", "infra-mode")], winner)

    def test_store_operations_print_nothing(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
            self.store.put("test-service", "synthetic-key")
            self.store.get("test-service")
        self.assertEqual(output.getvalue(), "")

    def test_non_macos_reports_fixed_unavailable_message(self):
        with patch.object(secret_store.sys, "platform", "linux"):
            with self.assertRaises(secret_store.StoreError) as error:
                secret_store.KeychainStore()
        self.assertEqual(str(error.exception), secret_store._UNAVAILABLE)


@unittest.skipUnless(sys.platform == "darwin", "Apple frameworks require macOS")
class NativeRequestTests(unittest.TestCase):
    """Real CF values and ACL creation; all item I/O is intercepted, never live."""

    def setUp(self):
        self.native = secret_store._Security()
        self.cf = self.native.cf
        self.cf.CFDictionaryGetValue.argtypes = [C.c_void_p, C.c_void_p]
        self.cf.CFDictionaryGetValue.restype = C.c_void_p
        self.cf.CFArrayGetCount.argtypes = [C.c_void_p]
        self.cf.CFArrayGetCount.restype = C.c_long

    def test_add_passes_exact_bytes_and_explicit_empty_trust_list(self):
        seen = []
        original_access = self.native.sec.SecAccessCreate

        def access(descriptor, trusted, result):
            self.assertTrue(trusted)
            self.assertEqual(self.cf.CFArrayGetCount(trusted), 0)
            seen.append("empty-trust")
            return original_access(descriptor, trusted, result)

        def add(attributes, result):
            data = self.cf.CFDictionaryGetValue(
                attributes, self.native.keys["kSecValueData"])
            self.assertEqual(C.string_at(self.cf.CFDataGetBytePtr(data),
                                        self.cf.CFDataGetLength(data)), b"synthetic-key")
            self.assertTrue(self.cf.CFDictionaryGetValue(
                attributes, self.native.keys["kSecAttrAccess"]))
            seen.append("add")
            return 0

        with patch.object(self.native.sec, "SecAccessCreate", side_effect=access), \
                patch.object(self.native.sec, "SecItemAdd", side_effect=add):
            self.assertTrue(self.native.add("synthetic-service", "test", b"synthetic-key"))
        self.assertEqual(seen, ["empty-trust", "add"])

    def test_native_lookup_copies_data_and_releases_the_result(self):
        def lookup(query, result):
            data = self.cf.CFDataCreate(None, b"synthetic-key", 13)
            C.cast(result, C.POINTER(C.c_void_p))[0] = data
            return 0

        with patch.object(self.native.sec, "SecItemCopyMatching", side_effect=lookup):
            self.assertEqual(self.native.get("synthetic-service", "test"), b"synthetic-key")

    def test_only_not_found_becomes_none_other_errors_fail_closed(self):
        with patch.object(self.native.sec, "SecItemCopyMatching", return_value=-25300):
            self.assertIsNone(self.native.get("synthetic-service", "test"))
        with patch.object(self.native.sec, "SecItemCopyMatching", return_value=-25308):
            with self.assertRaises(secret_store.StoreError) as error:
                self.native.get("synthetic-service", "test")
            self.assertEqual(str(error.exception), secret_store._ACCESS)


@unittest.skipUnless(sys.platform == "darwin" and
                     os.environ.get("INFRA_TEST_ISOLATED_KEYCHAIN") == "1",
                     "Opt in to a disposable dummy-only Keychain test")
class IsolatedKeychainTests(unittest.TestCase):
    """Never queries existing/default items; checks only settings metadata."""

    def test_native_roundtrip_in_disposable_keychain(self):
        native = secret_store._Security()
        sec, cf = native.sec, native.cf
        for name, arguments in (
            ("SecKeychainCreate", [C.c_char_p, C.c_uint32, C.c_void_p,
                                   C.c_ubyte, C.c_void_p, C.POINTER(C.c_void_p)]),
            ("SecKeychainDelete", [C.c_void_p]),
            ("SecKeychainCopySearchList", [C.POINTER(C.c_void_p)]),
            ("SecKeychainCopyDefault", [C.POINTER(C.c_void_p)]),
            ("SecKeychainSetDefault", [C.c_void_p]),
            ("SecKeychainGetUserInteractionAllowed", [C.POINTER(C.c_ubyte)]),
            ("SecKeychainSetUserInteractionAllowed", [C.c_ubyte]),
        ):
            function = getattr(sec, name)
            function.argtypes, function.restype = arguments, C.c_int32
        cf.CFEqual.argtypes, cf.CFEqual.restype = [C.c_void_p, C.c_void_p], C.c_ubyte
        search, default, keychain = C.c_void_p(), C.c_void_p(), C.c_void_p()
        interaction = C.c_ubyte()
        if (sec.SecKeychainCopySearchList(C.byref(search)) or
                sec.SecKeychainCopyDefault(C.byref(default)) or
                sec.SecKeychainGetUserInteractionAllowed(C.byref(interaction))):
            for reference in (search, default):
                if reference.value:
                    cf.CFRelease(reference)
            self.skipTest("Keychain settings unavailable; no item operations attempted")
        try:
            self.assertEqual(sec.SecKeychainSetUserInteractionAllowed(False), 0)
            with tempfile.TemporaryDirectory(prefix="infra-dummy-keychain-") as directory:
                path = os.fsencode(os.path.join(directory, "dummy.keychain"))
                password = b"synthetic-keychain-password"
                status = sec.SecKeychainCreate(
                    path, len(password), password, False, None, C.byref(keychain))
                try:
                    if status:
                        self.skipTest(f"Disposable native Keychain unavailable (status {status})")
                    store = secret_store.KeychainStore(
                        _backend=secret_store._Security(keychain=keychain.value))
                    self.assertIsNone(store.get("infra-synthetic-only", "synthetic-account"))
                    store.put("infra-synthetic-only", "synthetic-key", "synthetic-account")
                    # The production ACL may require a real owner confirmation.
                    # Do not enable UI or weaken that ACL merely to pass this test.
                    lookup = store._backend.sec.SecItemCopyMatching
                    statuses = []

                    def observe_lookup(*arguments):
                        result = lookup(*arguments)
                        statuses.append(result)
                        return result

                    with patch.object(store._backend.sec, "SecItemCopyMatching",
                                      side_effect=observe_lookup):
                        try:
                            value = store.get("infra-synthetic-only", "synthetic-account")
                        except secret_store.StoreError:
                            if statuses and statuses[-1] in (-25293, -25308, -25315):
                                self.skipTest(
                                    "Native write succeeded; retrieval authorization unavailable "
                                    f"with prompts disabled (status {statuses[-1]})")
                            self.fail(f"Native retrieval returned OSStatus {statuses}; prompts disabled")
                    self.assertEqual(value, "synthetic-key")
                    store.put("infra-synthetic-only", "synthetic-key", "synthetic-account")
                    with self.assertRaises(secret_store.StoreError):
                        store.put("infra-synthetic-only", "different-key", "synthetic-account")
                finally:
                    if keychain.value:
                        current = C.c_void_p()
                        if sec.SecKeychainCopyDefault(C.byref(current)) == 0:
                            try:
                                if cf.CFEqual(current, keychain):
                                    self.assertEqual(sec.SecKeychainSetDefault(default), 0)
                            finally:
                                cf.CFRelease(current)
                        self.assertEqual(sec.SecKeychainDelete(keychain), 0)
                        cf.CFRelease(keychain)
                        keychain = C.c_void_p()
        finally:
            self.assertEqual(sec.SecKeychainSetUserInteractionAllowed(interaction.value), 0)
            for original, function in ((search, sec.SecKeychainCopySearchList),
                                       (default, sec.SecKeychainCopyDefault)):
                current = C.c_void_p()
                try:
                    self.assertEqual(function(C.byref(current)), 0)
                    self.assertTrue(cf.CFEqual(original, current),
                                    "Keychain settings changed during isolated test")
                finally:
                    if current.value:
                        cf.CFRelease(current)
                    cf.CFRelease(original)


if __name__ == "__main__":
    unittest.main()
