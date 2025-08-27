# src/ui_main_window.py
import customtkinter as ctk
import os
from ui_add_game_view import AddGameView

class MainWindow(ctk.CTk):
    def __init__(self, app_controller):
        super().__init__()
        self.app = app_controller
        self.SYSTEM_FONT = "Segoe UI" if os.name == 'nt' else "System"
        self.BODY_FONT = ctk.CTkFont(family=self.SYSTEM_FONT, size=14)
        self.BOLD_FONT = ctk.CTkFont(family=self.SYSTEM_FONT, size=16, weight="bold")
        self.GRAY_FONT = ctk.CTkFont(family=self.SYSTEM_FONT, size=12)
        
        self.title("游戏云存档管家")
        self.geometry("900x600")
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)
        
        self.current_view = None
        self.game_widgets = {}

        self._build_base_ui()
        self.show_game_list_view()

    def _build_base_ui(self):
        # -- Top Bar (无改动) --
        self.top_frame = ctk.CTkFrame(self, height=50, corner_radius=0)
        self.top_frame.grid(row=0, column=0, sticky="ew")
        self.top_frame.grid_columnconfigure(1, weight=1)
        self.sync_status_label = ctk.CTkLabel(self.top_frame, text="未登录", font=self.BODY_FONT, text_color="gray")
        self.sync_status_label.grid(row=0, column=2, padx=10, pady=10)
        self.login_button = ctk.CTkButton(self.top_frame, text="登录", command=self.app.prompt_login, font=self.BODY_FONT)
        self.login_button.grid(row=0, column=3, padx=10, pady=10)
        # -- Main Content Area (无改动) --
        self.main_content_frame = ctk.CTkFrame(self, fg_color="transparent")
        self.main_content_frame.grid(row=1, column=0, sticky="nsew")
        self.main_content_frame.grid_columnconfigure(0, weight=1)
        self.main_content_frame.grid_rowconfigure(0, weight=1)

    def switch_view(self, new_view_frame):
        if self.current_view:
            self.current_view.destroy()
        self.current_view = new_view_frame
        self.current_view.grid(row=0, column=0, sticky="nsew")

    def show_game_list_view(self):
        game_list_frame = self._build_game_list_view()
        self.switch_view(game_list_frame)

    def show_add_game_view(self):
        add_game_frame = AddGameView(self.main_content_frame, self.app)
        self.switch_view(add_game_frame)
        
    def _build_game_list_view(self):
        view_frame = ctk.CTkFrame(self.main_content_frame, fg_color="transparent")
        view_frame.grid_columnconfigure(0, weight=1)

        header_frame = ctk.CTkFrame(view_frame)
        header_frame.grid(row=0, column=0, padx=10, pady=10, sticky="ew")
        header_frame.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(header_frame, text="我的游戏库", font=self.BOLD_FONT).pack(side="left", padx=10, pady=5)
        ctk.CTkButton(header_frame, text="✚ 添加游戏", command=self.app.prompt_add_game, font=self.BODY_FONT).pack(side="right", padx=10, pady=5)

        scroll_frame = ctk.CTkScrollableFrame(view_frame, fg_color="transparent")
        scroll_frame.grid(row=1, column=0, padx=10, pady=0, sticky="nsew")
        scroll_frame.grid_columnconfigure(0, weight=1)
        view_frame.grid_rowconfigure(1, weight=1)

        self.game_widgets.clear()
        games = self.app.config_manager.get_games()
        
        if not games:
            ctk.CTkLabel(scroll_frame, text="游戏库为空", font=self.BODY_FONT).pack(pady=50)
        else:
            for i, game in enumerate(games):
                game_frame = ctk.CTkFrame(scroll_frame)
                game_frame.grid(row=i, column=0, padx=5, pady=5, sticky="ew")
                game_frame.grid_columnconfigure(0, weight=1)
                game_frame.grid_columnconfigure(1, weight=1)
                game_frame.grid_columnconfigure(2, weight=0)

                left_panel = ctk.CTkFrame(game_frame, fg_color="transparent")
                left_panel.grid(row=0, column=0, rowspan=2, padx=10, pady=5, sticky="w")
                ctk.CTkLabel(left_panel, text=game['name'], font=self.BOLD_FONT).pack(side="left", anchor="w")
                
                remove_button = ctk.CTkButton(
                    left_panel, text="×", width=20, height=20, fg_color="transparent", 
                    text_color="gray", hover_color="#555555",
                    command=lambda g=game: self.app.prompt_remove_game(g)
                )
                remove_button.pack(side="left", anchor="w", padx=(5,0))
                
                center_panel = ctk.CTkFrame(game_frame, fg_color="transparent")
                center_panel.grid(row=0, column=1, rowspan=2, padx=10, pady=5, sticky="nsew")
                center_panel.grid_rowconfigure(0, weight=1)
                center_panel.grid_rowconfigure(1, weight=1)
                
                status_label = ctk.CTkLabel(center_panel, text="初始化...", font=self.BODY_FONT, text_color="gray")
                status_label.grid(row=0, column=0, sticky="e")

                denormalized_path = self.app.game_manager.denormalize_path(game)
                path_display_text = denormalized_path or "路径无效"
                local_save_exists = denormalized_path and os.path.isdir(denormalized_path)
                
                ctk.CTkLabel(center_panel, text=f"存档: {path_display_text}", font=self.GRAY_FONT, text_color="gray").grid(row=1, column=0, sticky="e")
                
                # --- 动态按钮逻辑 ---
                if local_save_exists:
                    action_button = ctk.CTkButton(
                        game_frame, text="同步", width=80, font=self.BODY_FONT,
                        command=lambda g=game: self.app.manual_sync_game(g)
                    )
                else:
                    action_button = ctk.CTkButton(
                        game_frame, text="下载", width=80, font=self.BODY_FONT,
                        fg_color="#1F6AA5", hover_color="#144870", # 使用不同颜色以区分
                        command=lambda g=game: self.app.manual_download_game(g)
                    )
                    # 如果本地不存在，初始状态提示用户
                    status_label.configure(text="可从云端恢复", text_color="cyan")
                
                action_button.grid(row=0, column=2, rowspan=2, padx=10, pady=10, sticky="e")
                # ----------------------
                
                self.game_widgets[game['id']] = {
                    "status_label": status_label,
                    "action_button": action_button
                }
        
        self.after(100, self.app.start_monitoring)
        return view_frame

    def update_game_status(self, game_id, event_type, message):
        if game_id in self.game_widgets:
            widgets = self.game_widgets[game_id]
            color = "white"; btn_state = "normal"

            if event_type == "error" or event_type == "sync_fail": color = "red"
            elif event_type in ["pending_close", "sync_start"]: btn_state = "disabled"; color = "yellow"
            elif event_type == "sync_success": color = "green"
            elif "监控中" in message or "待命" in message: color = "green"
            else: color = "gray"; btn_state = "disabled"

            widgets['status_label'].configure(text=message, text_color=color)
            if 'action_button' in widgets:
                widgets['action_button'].configure(state=btn_state)

    def update_login_status(self, is_logged_in, message=""):
        if is_logged_in:
            self.sync_status_label.configure(text=f"已登录: {message}", text_color="green")
            self.login_button.configure(text="刷新配置", command=lambda: self.app.sync_cloud_config(upload_after_change=False))
        else:
            self.sync_status_label.configure(text=f"未登录: {message}", text_color="gray")
            self.login_button.configure(text="登录", command=self.app.prompt_login)