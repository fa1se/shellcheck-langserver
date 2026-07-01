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
mkdir -p ~/.local/bin && curl -fsSL https://raw.githubusercontent.com/fa1se/shellcheck-langserver/refs/heads/master/shellcheck-langserver -o ~/.local/bin/shellcheck-langserver && chmod +x ~/.local/bin/shellcheck-langserver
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
