local function file_tree(toggle)
    return function()
        require("neo-tree.command").execute({
            source = "filesystem",
            toggle = toggle,
            -- Oil sets its filetype before it switches to an acwrite buffer.
            reveal = vim.bo.buftype == "" and vim.bo.filetype ~= "oil",
        })
    end
end

return {
    "nvim-neo-tree/neo-tree.nvim",
    branch = "v3.x",
    dependencies = {
        "nvim-lua/plenary.nvim",
        "MunifTanjim/nui.nvim",
        "nvim-tree/nvim-web-devicons",
    },
    cmd = "Neotree",
    keys = {
        { "<leader>E", file_tree(true), desc = "Toggle file tree" },
        { "<leader>fe", file_tree(false), desc = "Reveal file in tree" },
    },
    opts = {
        hide_root_node = true,
        retain_hidden_root_indent = true,
        default_component_configs = {
            name = { use_git_status_colors = false },
        },
        window = {
            width = 32,
            mappings = {
                ["h"] = "close_node",
                ["l"] = "open",
            },
        },
        filesystem = {
            hijack_netrw_behavior = "disabled", -- Keep Oil as the directory editor.
            follow_current_file = { enabled = true },
            group_empty_dirs = true,
            use_libuv_file_watcher = true,
            filtered_items = {
                hide_dotfiles = false,
                show_hidden_count = false,
                hide_by_name = { ".git", ".DS_Store", ".venv", "node_modules" },
            },
        },
    },
}
