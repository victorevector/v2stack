"""Native macOS generic-password storage for trusted local setup.

Values stay in process memory and the Keychain; this module starts no processes
and prints nothing. The caller must not log returned values. This is not an
isolation boundary against other code running as the same user.

API signatures and ACL semantics follow Apple's Security/CoreFoundation SDK
headers: SecItem.h, SecAccess.h, CFDictionary.h, CFArray.h, and CFData.h.
SecAccessCreate with an empty trusted-application array requires confirmation;
NULL would implicitly trust the creating application. This legacy file-Keychain
ACL deliberately matches items readable by /usr/bin/security.
"""

from __future__ import annotations

import ctypes as C
from contextlib import contextmanager
import hmac
import sys


class StoreError(Exception):
    """A fixed, non-secret diagnostic suitable for the setup command."""


_UNAVAILABLE = "Native macOS Keychain is unavailable."
_ACCESS = "Keychain access failed or was denied."
_REFERENCE = "Keychain reference must be non-empty text without null bytes."
_VALUE = "Credential must be non-empty, single-line UTF-8 text."
_CONFLICT = "Keychain item already contains a different value."
_NOT_FOUND = -25300
_DUPLICATE = -25299


def _encoded(text: str, message: str, *, single_line: bool = False) -> bytes:
    if not isinstance(text, str) or not text or "\x00" in text:
        raise StoreError(message)
    if single_line and any(char in text for char in "\r\n"):
        raise StoreError(message)
    try:
        return text.encode("utf-8")
    except UnicodeError:
        raise StoreError(message) from None


class _Security:
    """Small ctypes adapter. Explicit keychain is an isolated-test hook only."""

    def __init__(self, *, keychain: int | None = None):
        if sys.platform != "darwin":
            raise StoreError(_UNAVAILABLE)
        try:
            self.cf = C.CDLL(
                "/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation"
            )
            self.sec = C.CDLL("/System/Library/Frameworks/Security.framework/Security")
            self._bind()
        except (OSError, AttributeError, ValueError):
            raise StoreError(_UNAVAILABLE) from None
        self.keychain = keychain

    def _bind(self) -> None:
        # CFIndex is signed long; OSStatus is a signed 32-bit integer.
        signatures = (
            (self.cf, "CFRelease", None, [C.c_void_p]),
            (self.cf, "CFStringCreateWithBytes", C.c_void_p,
             [C.c_void_p, C.c_void_p, C.c_long, C.c_uint32, C.c_ubyte]),
            (self.cf, "CFDataCreate", C.c_void_p,
             [C.c_void_p, C.c_void_p, C.c_long]),
            (self.cf, "CFDataGetLength", C.c_long, [C.c_void_p]),
            (self.cf, "CFDataGetBytePtr", C.c_void_p, [C.c_void_p]),
            (self.cf, "CFGetTypeID", C.c_ulong, [C.c_void_p]),
            (self.cf, "CFDataGetTypeID", C.c_ulong, []),
            (self.cf, "CFDictionaryCreateMutable", C.c_void_p,
             [C.c_void_p, C.c_long, C.c_void_p, C.c_void_p]),
            (self.cf, "CFDictionarySetValue", None,
             [C.c_void_p, C.c_void_p, C.c_void_p]),
            (self.cf, "CFArrayCreate", C.c_void_p,
             [C.c_void_p, C.POINTER(C.c_void_p), C.c_long, C.c_void_p]),
            (self.sec, "SecItemCopyMatching", C.c_int32,
             [C.c_void_p, C.POINTER(C.c_void_p)]),
            (self.sec, "SecItemAdd", C.c_int32,
             [C.c_void_p, C.POINTER(C.c_void_p)]),
            (self.sec, "SecAccessCreate", C.c_int32,
             [C.c_void_p, C.c_void_p, C.POINTER(C.c_void_p)]),
        )
        for library, name, result, arguments in signatures:
            function = getattr(library, name)
            function.restype = result
            function.argtypes = arguments
        self.keys = {
            name: C.c_void_p.in_dll(self.sec, name).value
            for name in (
                "kSecClass", "kSecClassGenericPassword", "kSecAttrService",
                "kSecAttrAccount", "kSecReturnData", "kSecMatchLimit",
                "kSecMatchLimitOne", "kSecValueData", "kSecAttrAccess",
                "kSecMatchSearchList", "kSecUseKeychain",
            )
        }
        self.true = C.c_void_p.in_dll(self.cf, "kCFBooleanTrue").value
        # These exported symbols are callback structs, not pointer variables.
        self.dict_keys = C.addressof(C.c_byte.in_dll(
            self.cf, "kCFTypeDictionaryKeyCallBacks"))
        self.dict_values = C.addressof(C.c_byte.in_dll(
            self.cf, "kCFTypeDictionaryValueCallBacks"))
        self.array_values = C.addressof(C.c_byte.in_dll(
            self.cf, "kCFTypeArrayCallBacks"))

    @contextmanager
    def _objects(self):
        owned: list[int] = []

        def own(reference):
            if not reference:
                raise StoreError(_ACCESS)
            owned.append(reference)
            return reference

        try:
            yield own
        finally:
            for reference in reversed(owned):
                self.cf.CFRelease(reference)

    def _string(self, text: str, own):
        data = _encoded(text, _REFERENCE)
        return own(self.cf.CFStringCreateWithBytes(
            None, data, len(data), 0x08000100, False))

    def _array(self, references, own):
        values = (C.c_void_p * len(references))(*references)
        return own(self.cf.CFArrayCreate(
            None, values, len(references), self.array_values))

    def _set(self, dictionary, name, value):
        self.cf.CFDictionarySetValue(dictionary, self.keys[name], value)

    def _query(self, service: str, account: str, own):
        query = own(self.cf.CFDictionaryCreateMutable(
            None, 0, self.dict_keys, self.dict_values))
        self._set(query, "kSecClass", self.keys["kSecClassGenericPassword"])
        self._set(query, "kSecAttrService", self._string(service, own))
        self._set(query, "kSecAttrAccount", self._string(account, own))
        return query

    def get(self, service: str, account: str) -> bytes | None:
        with self._objects() as own:
            query = self._query(service, account, own)
            self._set(query, "kSecReturnData", self.true)
            self._set(query, "kSecMatchLimit", self.keys["kSecMatchLimitOne"])
            if self.keychain is not None:
                self._set(query, "kSecMatchSearchList",
                          self._array([self.keychain], own))
            result = C.c_void_p()
            status = self.sec.SecItemCopyMatching(query, C.byref(result))
            if result.value:
                own(result.value)
            if status == _NOT_FOUND:
                return None
            if status or not result.value:
                raise StoreError(_ACCESS)
            if self.cf.CFGetTypeID(result) != self.cf.CFDataGetTypeID():
                raise StoreError(_ACCESS)
            length = self.cf.CFDataGetLength(result)
            data = self.cf.CFDataGetBytePtr(result)
            if length < 0 or (length and not data):
                raise StoreError(_ACCESS)
            return C.string_at(data, length)

    def add(self, service: str, account: str, value: bytes) -> bool:
        with self._objects() as own:
            attributes = self._query(service, account, own)
            data = own(self.cf.CFDataCreate(None, value, len(value)))
            self._set(attributes, "kSecValueData", data)
            # Empty != NULL: no application gets implicit trusted access.
            trusted = self._array([], own)
            access = C.c_void_p()
            status = self.sec.SecAccessCreate(
                self._string(service, own), trusted, C.byref(access))
            if access.value:
                own(access.value)
            if status or not access.value:
                raise StoreError(_ACCESS)
            self._set(attributes, "kSecAttrAccess", access.value)
            if self.keychain is not None:
                self._set(attributes, "kSecUseKeychain", self.keychain)
            status = self.sec.SecItemAdd(attributes, None)
            if status == _DUPLICATE:
                return False
            if status:
                raise StoreError(_ACCESS)
            return True


class KeychainStore:
    """Read or create generic items; never overwrite an existing different key."""

    def __init__(self, *, _backend=None):
        self._backend = _backend if _backend is not None else _Security()

    def get(self, service: str, account: str = "infra-mode") -> str | None:
        _encoded(service, _REFERENCE)
        _encoded(account, _REFERENCE)
        value = self._backend.get(service, account)
        if value is None:
            return None
        try:
            text = value.decode("utf-8")
        except UnicodeError:
            raise StoreError(_VALUE) from None
        _encoded(text, _VALUE, single_line=True)
        return text

    def put(self, service: str, value: str, account: str = "infra-mode") -> None:
        data = _encoded(value, _VALUE, single_line=True)
        existing = self.get(service, account)
        if existing is None and self._backend.add(service, account, data):
            return
        if existing is None:  # Another writer won SecItemAdd's duplicate race.
            existing = self.get(service, account)
        if existing is None or not hmac.compare_digest(existing.encode("utf-8"), data):
            raise StoreError(_CONFLICT)
