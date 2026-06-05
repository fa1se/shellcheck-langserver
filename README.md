# ShellCheck Language Server

A simple language server for [ShellCheck](https://www.shellcheck.net).

Features:

* Diagnostics

* Quick fixes

## Install

Prerequisites:

* ShellCheck

* Python 3.9+

```bash
install -Dm 755 ./shellcheck-langserver ~/.local/bin/
```

## Setup

For Neovim 0.11+:

```lua
vim.lsp.config('shellcheck', {
	cmd = { 'shellcheck-langserver' },
	filetypes = { 'sh', 'bash' },
})
vim.lsp.enable('shellcheck')
```
