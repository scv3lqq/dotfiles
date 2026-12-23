return {
    {
        "mason-org/mason.nvim",
        config = function() require("mason").setup() end,
    },
    {
        "mason-org/mason-lspconfig.nvim",
        dependencies = { "mason-org/mason.nvim", "neovim/nvim-lspconfig" },
        config = function()
            require("mason-lspconfig").setup({
                ensure_installed = { "gopls", "basedpyright", "ruff", "lua_ls", "yamlls", "dockerls" },
                automatic_enable = true,
            })
        end,
    },
    {
        "WhoIsSethDaniel/mason-tool-installer.nvim",
        dependencies = { "mason-org/mason.nvim" },
        opts = {
            ensure_installed = { "dockerfmt", "hadolint", "dockerfile-language-server", "prettier" },
        },
    },
    {
        "neovim/nvim-lspconfig",
        dependencies = { "saghen/blink.cmp" },
        config = function()
            local capabilities = require("blink.cmp").get_lsp_capabilities()

            -- Apply capabilities to all servers
            vim.lsp.config("*", { capabilities = capabilities })

            -- Server-specific settings
            vim.lsp.config("dockerls", {
                root_dir = function(bufnr, on_dir)
                    local name = vim.api.nvim_buf_get_name(bufnr)
                    on_dir(vim.fs.root(bufnr, { "Dockerfile", ".git" }) or vim.fs.dirname(name))
                end,
            })

            vim.lsp.config("gopls", {
                settings = {
                    gopls = {
                        analyses = { unusedparams = true },
                        staticcheck = true,
                        gofumpt = true,
                        usePlaceholders = false,
                        completeUnimported = true,
                        ["local"] = "",
                    },
                },
            })

            vim.lsp.config("basedpyright", {
                settings = {
                    basedpyright = {
                        analysis = {
                            autoSearchPaths = true,
                            useLibraryCodeForTypes = true,
                        },
                    },
                },
            })

            vim.lsp.config("lua_ls", {
                settings = {
                    Lua = { diagnostics = { globals = { "vim" } } },
                },
            })

            vim.lsp.config("yamlls", {
                settings = {
                    yaml = {
                        schemaStore = { enable = true, url = "" },
                    },
                },
            })

            vim.api.nvim_create_autocmd("LspAttach", {
                callback = function(event)
                    local map = function(keys, func, desc)
                        vim.keymap.set("n", keys, func, { buffer = event.buf, desc = desc })
                    end
                    map("gd", vim.lsp.buf.definition, "Go to definition")
                    map("gr", vim.lsp.buf.references, "References")
                    map("gi", vim.lsp.buf.implementation, "Implementation")
                    map("gt", vim.lsp.buf.type_definition, "Type definition")
                    map("K", vim.lsp.buf.hover, "Hover docs")
                    map("<leader>rn", vim.lsp.buf.rename, "Rename")
                    map("<leader>ca", vim.lsp.buf.code_action, "Code action")
                    map("<leader>e", vim.diagnostic.open_float, "Show diagnostic")
                    map("]d", vim.diagnostic.goto_next, "Next diagnostic")
                    map("[d", vim.diagnostic.goto_prev, "Prev diagnostic")
                end,
            })

            -- Organize Go imports on save via gopls code action
            vim.api.nvim_create_autocmd("BufWritePre", {
                pattern = "*.go",
                callback = function()
                    vim.lsp.buf.code_action({
                        context = { only = { "source.organizeImports" } },
                        apply = true,
                    })
                end,
            })
        end,
    },
    {
        "stevearc/conform.nvim",
        config = function()
            require("conform").setup({
                format_on_save = function(bufnr)
                    local ft = vim.bo[bufnr].filetype
                    if ft == "json" or ft == "dockerfile" then
                        return { timeout_ms = 3000, lsp_format = "never" }
                    end
                end,
                formatters_by_ft = {
                    python = { "ruff_organize_imports", "ruff_format" },
                    lua = { "stylua" },
                    json = { "prettier" },
                    dockerfile = { "dockerfmt" },
                    jsonc = { "prettier" },
                    yaml = { "prettier" },
                    proto = { "buf" },
                },
            })
            vim.keymap.set("n", "<leader>fo", function()
                require("conform").format({ async = true, lsp_format = "fallback" })
            end, { desc = "Format" })
        end,
    },
}
