return {
    "sainnhe/gruvbox-material",
    priority = 1000,
    config = function()
        vim.o.background = "dark"
        vim.g.gruvbox_material_background = "hard"
        vim.g.gruvbox_material_foreground = "original"
        vim.g.gruvbox_material_colors_override = {
            bg0 = { "#111110", "234" },
            bg1 = { "#20201e", "235" },
            bg2 = { "#252421", "235" },
            bg3 = { "#393530", "237" },
            bg4 = { "#403a34", "237" },
            bg5 = { "#514941", "239" },
        }
        local group = vim.api.nvim_create_augroup("GruvboxMaterialParameters", { clear = true })
        vim.api.nvim_create_autocmd("ColorScheme", {
            group = group,
            pattern = "gruvbox-material",
            callback = function()
                vim.api.nvim_set_hl(0, "TSParameter", { link = "Orange" })
                vim.api.nvim_set_hl(0, "TSParameterReference", { link = "Orange" })
            end,
        })
        vim.cmd.colorscheme("gruvbox-material")
    end,
}
