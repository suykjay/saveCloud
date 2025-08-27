# src/main.py

import customtkinter as ctk
import os
import threading
import logging
from tkinter import messagebox

from config_manager import ConfigManager
from game_manager import GameManager
from s3_handler import S3Handler
from sync_manager import SyncManager
from ui_login_window import LoginWindow
from ui_main_window import MainWindow

# 日志和路径配置
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
APP_NAME = "GameSaveManager"
if os.name == 'nt':
    APP_DATA_PATH = os.path.join(os.path.expanduser('~'), 'AppData', 'Local', APP_NAME)
else:
    APP_DATA_PATH = os.path.join(os.path.expanduser('~'), '.config', APP_NAME)


class App:
    def __init__(self):
        ctk.set_appearance_mode("System")
        ctk.set_default_color_theme("blue")
        
        self.s3_handler = None
        self.is_logged_in = False
        
        self.config_manager = ConfigManager(app_data_path=APP_DATA_PATH)
        self.game_manager = GameManager(config_manager=self.config_manager)
        self.sync_manager = SyncManager(self.game_manager, None, self.on_sync_event)
        
        self.main_window = MainWindow(app_controller=self)
        self.main_window.protocol("WM_DELETE_WINDOW", self.on_closing)
        
        self.sync_manager.start()
        self.attempt_auto_login()

    # --- 视图切换 ---
    def show_game_list_view(self):
        self.main_window.show_game_list_view()

    def prompt_add_game(self):
        self.main_window.show_add_game_view()

    # --- 游戏管理和同步逻辑 ---
    def on_game_added(self, new_game_info):
        logging.info(f"New game added: {new_game_info['name']}")
        self.show_game_list_view()
        if self.is_logged_in:
            self.sync_cloud_config(upload_after_change=True)
    
    def start_monitoring(self):
        """
        由 MainWindow 调用。
        1. 启动文件系统监控。
        2. 对每个游戏执行一次初次启动同步检查。
        """
        if self.is_logged_in:
            self.sync_manager.monitor_all_games() # 启动 watchdog 监控
            # 对每个游戏执行一次初次启动检查 (只在本地更新时上传)
            for game in self.config_manager.get_games():
                threading.Thread(target=self.sync_manager.perform_sync, args=(game, False), daemon=True).start()
        else:
            for game in self.config_manager.get_games():
                self.on_sync_event(game['id'], 'status_update', '请先登录')

    def on_sync_event(self, game_id, event_type, data=None):
        if event_type == "conflict":
            game_info = data
            self.main_window.after(0, self.handle_sync_conflict, game_info)
        else:
            message = data if isinstance(data, str) else ""
            self.main_window.after(0, self.main_window.update_game_status, game_id, event_type, message)
        
        # 如果同步成功 (无论是上传还是下载)，都刷新列表以确保按钮状态正确
        if event_type == "sync_success":
            self.main_window.after(1500, self.show_game_list_view)

        # 如果是上传或下载失败，短暂显示失败信息后恢复
        if event_type == "sync_fail":
            def reset_status_after_fail():
                self.show_game_list_view() # 刷新UI以显示正确的状态和按钮
            self.main_window.after(3000, reset_status_after_fail)

    def handle_sync_conflict(self, game_info):
        msg = f"游戏 '{game_info['name']}' 的云端存档比本地新。\n\n" \
              "• 是: 用你的本地存档覆盖云端 (上传)。\n" \
              "• 否: 用云端存档覆盖你的本地存档 (下载)。"
        
        choice = messagebox.askquestion("存档冲突", msg, icon='warning', type=messagebox.YESNO)

        if choice == 'yes':
            threading.Thread(target=self.sync_manager.upload_save, args=(game_info,), daemon=True).start()
        elif choice == 'no':
            threading.Thread(target=self.sync_manager.download_latest_save, args=(game_info,), daemon=True).start()
        else:
            self.on_sync_event(game_info['id'], "status_update", "操作已取消")

    def manual_sync_game(self, game_info):
        """用户点击手动同步按钮时触发"""
        if not self.is_logged_in:
            messagebox.showwarning("未登录", "请先登录才能进行同步。")
            return
        
        logging.info(f"Manual sync requested for '{game_info['name']}'.")
        threading.Thread(target=self.sync_manager.perform_sync, args=(game_info, True), daemon=True).start()

    def manual_download_game(self, game_info):
        """用户点击手动下载按钮时触发"""
        if not self.is_logged_in:
            messagebox.showwarning("未登录", "请先登录才能下载存档。")
            return
        
        logging.info(f"Manual download requested for '{game_info['name']}'.")
        threading.Thread(target=self.sync_manager.download_latest_save, args=(game_info,), daemon=True).start()

    def prompt_remove_game(self, game_info):
        """处理移除游戏的流程 (无改动)"""
        game_name = game_info['name']
        game_id = game_info['id']

        if not messagebox.askyesno("确认移除", f"你确定要从列表中移除游戏 '{game_name}' 吗？\n\n这不会删除你的本地存档文件。"):
            return

        delete_cloud_save = False
        if self.is_logged_in:
            if messagebox.askyesno("删除云端存档？", f"要同时删除 '{game_name}' 在云端的所有存档数据吗？\n\n警告：此操作不可恢复！"):
                delete_cloud_save = True

        self.game_manager.remove_game(game_id)
        
        if delete_cloud_save:
            cloud_folder = game_info['cloud_folder']
            bucket_name = self.config_manager.get_credentials()['bucket_name']
            
            def cloud_delete_thread():
                logging.info(f"Attempting to delete cloud folder: {cloud_folder} for game '{game_name}'.")
                success, msg = self.s3_handler.delete_folder(bucket_name, cloud_folder)
                if not success:
                    self.main_window.after(0, messagebox.showerror, "云端删除失败", msg)
                else:
                    logging.info(f"Cloud data for '{game_name}' deleted successfully.")

            threading.Thread(target=cloud_delete_thread, daemon=True).start()

        logging.info(f"Removed game '{game_name}' from local config.")
        self.show_game_list_view()
        
        if self.is_logged_in:
            self.sync_cloud_config(upload_after_change=True)

    # --- 登录与配置同步 (无改动) ---
    def on_login_success(self, credentials):
        logging.info("Login successful!")
        self.config_manager.save_credentials(
            credentials['endpoint_url'], credentials['aws_access_key_id'],
            credentials['aws_secret_access_key'], credentials['bucket_name'],
            credentials['region_name']
        )
        self.s3_handler = S3Handler(
            endpoint_url=credentials['endpoint_url'],
            aws_access_key_id=credentials['aws_access_key_id'],
            aws_secret_access_key=credentials['aws_secret_access_key'],
            region_name=credentials['region_name']
        )
        is_connected, msg = self.s3_handler.connect()
        if not is_connected:
            logging.error(f"Failed to connect main S3 handler after login: {msg}")
            self.main_window.update_login_status(False, "连接失败")
            return

        self.is_logged_in = True
        self.sync_manager.update_s3_handler(self.s3_handler)
        self.main_window.update_login_status(True, "登录成功")
        
        self.sync_cloud_config()
        self.start_monitoring()

    def sync_cloud_config(self, upload_after_change=False):
        if not self.is_logged_in or not self.s3_handler:
            logging.warning("Cannot sync app config: Not logged in or S3 handler is invalid.")
            self.main_window.update_login_status(self.is_logged_in, "未登录，无法同步配置")
            return
        self.main_window.update_login_status(True, "同步配置中...")
        threading.Thread(target=self._sync_config_thread, args=(upload_after_change,), daemon=True).start()

    def _sync_config_thread(self, upload_after_change):
        bucket_name = self.config_manager.get_credentials()['bucket_name']
        config_object_name = "user_data.json"
        local_config_path = self.config_manager.config_file_path
        
        sync_message = "操作取消"
        if upload_after_change:
            success, msg = self.s3_handler.upload_file(bucket_name, local_config_path, config_object_name)
            sync_message = "配置已上传" if success else f"上传失败: {msg}"
        else:
            m_folder = os.path.dirname(local_config_path)
            os.makedirs(m_folder, exist_ok=True)
            success, msg = self.s3_handler.download_file(bucket_name, config_object_name, local_config_path)
            if success:
                self.config_manager.config = self.config_manager._load_or_create_local_config()
                sync_message = "配置已同步"
            elif "云端文件不存在" in msg:
                s, m = self.s3_handler.upload_file(bucket_name, local_config_path, config_object_name)
                sync_message = "配置已上传" if s else f"上传失败: {m}"
            else:
                sync_message = f"同步失败: {msg}"
        
        self.main_window.after(0, self.main_window.update_login_status, True, sync_message)
        self.main_window.after(0, self.show_game_list_view)

    def attempt_auto_login(self):
        credentials = self.config_manager.get_credentials()
        if not credentials:
            self.main_window.update_login_status(False, "未提供凭据")
            return
        self.main_window.update_login_status(False, "自动登录中...")
        def auto_login_thread():
            s3_params = {
                'endpoint_url': credentials['endpoint_url'],
                'aws_access_key_id': credentials['aws_access_key_id'],
                'aws_secret_access_key': credentials['aws_secret_access_key'],
                'region_name': credentials['region_name']
            }
            temp_s3_handler = S3Handler(**s3_params)
            is_connected, _ = temp_s3_handler.connect()
            if is_connected:
                self.main_window.after(0, self.on_login_success, credentials)
            else:
                self.main_window.after(0, self.main_window.update_login_status, False, "自动登录失败")
        threading.Thread(target=auto_login_thread, name="auto_login_thread", daemon=True).start()

    def prompt_login(self):
        LoginWindow(self.main_window, callback_on_success=self.on_login_success)

    # --- 程序生命周期 (无改动) ---
    def on_closing(self):
        logging.info("Shutting down SyncManager...")
        self.sync_manager.stop()
        self.main_window.destroy()

    def run(self):
        self.main_window.mainloop()


if __name__ == "__main__":
    app = App()
    app.run()