return {
    "mfussenegger/nvim-lint",
    config = function()
        local lint = require("lint")
        lint.linters_by_ft = { dockerfile = { "hadolint" } }
        vim.api.nvim_create_autocmd({ "BufReadPost", "BufWritePost" }, {
            callback = function(event)
                if vim.bo[event.buf].filetype == "dockerfile" then
                    lint.try_lint()
                end
            end,
        })
    end,
}
