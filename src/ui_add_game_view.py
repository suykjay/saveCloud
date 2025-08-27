# src/ui_add_game_view.py (完整替换)
import customtkinter as ctk
from tkinter import filedialog
import os

class AddGameView(ctk.CTkFrame):
    def __init__(self, master, app_controller):
        super().__init__(master, fg_color="transparent")
        self.app = app_controller
        self.game_manager = app_controller.game_manager
        
        self.SYSTEM_FONT = "Segoe UI" if os.name == 'nt' else "System"
        self.BODY_FONT = ctk.CTkFont(family=self.SYSTEM_FONT, size=14)
        self.BOLD_FONT = ctk.CTkFont(family=self.SYSTEM_FONT, size=14, weight="bold")
        
        self.exe_path = ""
        self.save_path = ""
        
        self.build_ui()

    def build_ui(self):
        self.grid_columnconfigure(0, weight=1)

        ctk.CTkButton(self, text="⬅ 返回游戏列表", command=self.app.show_game_list_view, width=150, font=self.BODY_FONT).grid(row=0, column=0, padx=20, pady=10, sticky="w")
        ctk.CTkLabel(self, text="添加新游戏", font=ctk.CTkFont(family=self.SYSTEM_FONT, size=24, weight="bold")).grid(row=1, column=0, pady=(10, 20))

        # --- 步骤 1: 游戏名称 (必填) ---
        step1_frame = ctk.CTkFrame(self)
        step1_frame.grid(row=2, column=0, padx=20, pady=10, sticky="ew")
        step1_frame.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(step1_frame, text="1. 游戏名称 (必填)", font=self.BOLD_FONT).grid(row=0, column=0, columnspan=2, pady=10, padx=10, sticky="w")
        self.game_name_entry = ctk.CTkEntry(step1_frame, placeholder_text="例如: 艾尔登法环", font=self.BODY_FONT)
        self.game_name_entry.grid(row=1, column=0, columnspan=2, padx=10, pady=(0, 10), sticky="ew")

        # --- 步骤 2: 游戏启动程序 (可选) ---
        step2_frame = ctk.CTkFrame(self)
        step2_frame.grid(row=3, column=0, padx=20, pady=10, sticky="ew")
        step2_frame.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(step2_frame, text="2. 游戏启动程序 (.exe) - (可选, 用于自动同步)", font=self.BOLD_FONT).grid(row=0, column=0, columnspan=2, pady=10, padx=10, sticky="w")
        self.exe_path_entry = ctk.CTkEntry(step2_frame, state="disabled", font=self.BODY_FONT)
        self.exe_path_entry.grid(row=1, column=1, padx=10, pady=(0, 10), sticky="ew")
        ctk.CTkButton(step2_frame, text="浏览...", command=self.browse_exe, font=self.BODY_FONT).grid(row=1, column=0, padx=10, pady=(0, 10))
        
        # --- 步骤 3: 存档文件夹 (必填) ---
        step3_frame = ctk.CTkFrame(self)
        step3_frame.grid(row=4, column=0, padx=20, pady=10, sticky="ew")
        step3_frame.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(step3_frame, text="3. 存档所在的文件夹 (必填)", font=self.BOLD_FONT).grid(row=0, column=0, columnspan=2, pady=10, padx=10, sticky="w")
        self.save_path_entry = ctk.CTkEntry(step3_frame, state="disabled", font=self.BODY_FONT)
        self.save_path_entry.grid(row=1, column=1, padx=10, pady=(0, 10), sticky="ew")
        ctk.CTkButton(step3_frame, text="浏览...", command=self.browse_save_folder, font=self.BODY_FONT).grid(row=1, column=0, padx=10, pady=(0, 10))
        
        # --- 确认按钮 ---
        self.finish_button = ctk.CTkButton(self, text="完成添加", command=self.finish_add_game, font=self.BOLD_FONT)
        self.finish_button.grid(row=5, column=0, padx=20, pady=20, ipadx=10, ipady=5)
        self.status_label = ctk.CTkLabel(self, text="", font=self.BODY_FONT)
        self.status_label.grid(row=6, column=0, padx=20, pady=5)

    def browse_exe(self):
        path = filedialog.askopenfilename(title="选择游戏可执行文件", filetypes=(("Executable", "*.exe"),))
        if path:
            self.exe_path = path
            # 更新EXE路径输入框
            self.exe_path_entry.configure(state="normal")
            self.exe_path_entry.delete(0, "end")
            self.exe_path_entry.insert(0, path)
            self.exe_path_entry.configure(state="disabled")
            
            # 自动填充游戏名称输入框
            game_name_from_exe = os.path.splitext(os.path.basename(path))[0]
            self.game_name_entry.delete(0, "end")
            self.game_name_entry.insert(0, game_name_from_exe)

    def browse_save_folder(self):
        path = filedialog.askdirectory(title="选择存档所在的文件夹", mustexist=True)
        if path:
            self.save_path = path
            self.save_path_entry.configure(state="normal")
            self.save_path_entry.delete(0, "end")
            self.save_path_entry.insert(0, path)
            self.save_path_entry.configure(state="disabled")

    def finish_add_game(self):
        game_name = self.game_name_entry.get().strip()
        
        # 验证必填项
        if not game_name or not self.save_path:
            self.update_status("“游戏名称”和“存档文件夹”是必填项。", "red")
            return
        
        # 调用后端逻辑
        success, message, new_game = self.game_manager.add_game(game_name, self.exe_path, self.save_path)
        
        if success:
            self.update_status(message, "green")
            # 延迟后返回，给用户看清成功信息
            self.after(1500, lambda: self.app.on_game_added(new_game))
        else:
            self.update_status(message, "red")

    def update_status(self, text, color):
        self.status_label.configure(text=text, text_color=color)