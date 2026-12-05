# V² Stack

V² Stack, short for Victor Vector Stack, is my opinionated toolkit for building software with AI. It brings together the skills and workflows I use to take a rough idea through design, implementation, and verification.

## Use in Codex

Start with `$v2stack` and describe what you want. For example, `$v2stack People abandon setup halfway through. What should we change?` opens a product discussion. You can also invoke `$product-mode`, `$swe-mode`, or `$infra-mode` directly.

This pilot uses the three separately installed private modes. To add the entry point, run the following from the root of this checkout. Keep the checkout at the same path so the link picks up edits.

```sh
mkdir -p "$HOME/.agents/skills"
ln -s "$PWD/skills/v2stack" "$HOME/.agents/skills/"
```
