# src/sync_manager.py

import os
import time
import logging
import threading
import psutil
from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler

class GameSyncHandler(FileSystemEventHandler):
    """处理特定游戏存档目录的文件系统事件 (无改动)"""
    def __init__(self, game_info, sync_callback):
        self.game_info = game_info
        self.sync_callback = sync_callback
        # 修复点: 只有在提供了exe_path时才获取exe_name
        self.exe_name = os.path.basename(game_info['exe_path']) if game_info.get('exe_path') else None
        self.last_event_time = 0
        self.pending_sync = False

    def on_any_event(self, event):
        # 如果游戏没有配置exe，则不进行自动监控同步
        if not self.exe_name:
            return
            
        if event.is_directory or any(event.src_path.endswith(s) for s in ['~', '.tmp']):
            return
        if time.time() - self.last_event_time < 2:
            return
        self.last_event_time = time.time()
        logging.info(f"Change detected for '{self.game_info['name']}': {event.src_path}")
        if not self.pending_sync:
            self.pending_sync = True
            threading.Thread(target=self.check_process_and_sync, daemon=True).start()

    def is_process_running(self):
        if not self.exe_name: return False
        for proc in psutil.process_iter(['name']):
            if proc.info['name'].lower() == self.exe_name.lower():
                return True
        return False

    def check_process_and_sync(self):
        logging.info(f"Waiting for game process '{self.exe_name}' to close...")
        self.sync_callback(self.game_info['id'], "pending_close")
        while self.is_process_running():
            time.sleep(5)
        logging.info(f"Process '{self.exe_name}' has closed. Triggering sync.")
        self.sync_callback(self.game_info['id'], "sync_start")
        self.pending_sync = False


class SyncManager:
    """管理所有游戏的监控和同步任务 (核心逻辑重构)"""
    def __init__(self, game_manager, s3_handler, app_callback):
        self.game_manager = game_manager
        self.s3_handler = s3_handler
        self.app_callback = app_callback
        self.observer = Observer()
        self.watched_games = {}
        self.is_active = False

    def start(self):
        if not self.is_active: self.observer.start(); self.is_active = True; logging.info("SyncManager started.")
    def stop(self):
        if self.is_active: self.observer.stop(); self.observer.join(); self.is_active = False; logging.info("SyncManager stopped.")
    def update_s3_handler(self, new_handler): self.s3_handler = new_handler
    
    def monitor_all_games(self):
        self.observer.unschedule_all(); self.watched_games.clear()
        for game in self.game_manager.config_manager.get_games():
            if game.get('enabled', True): self._start_monitoring_game(game)
    
    def _start_monitoring_game(self, game):
        path = self.game_manager.denormalize_path(game)
        if path and os.path.isdir(path):
            # 只有提供了exe_path的游戏才会被自动监控
            if game.get('exe_path'):
                handler = GameSyncHandler(game, self._internal_sync_trigger)
                self.observer.schedule(handler, path, recursive=True)
                self.watched_games[game['id']] = handler
                self.app_callback(game['id'], "status_update", "监控中")
            else:
                self.app_callback(game['id'], "status_update", "待命 (无启动程序)")
        # 本地不存在路径的情况由App.start_monitoring处理，这里不再发送error
        # else: self.app_callback(game['id'], "error", "存档目录无效")
            
    def _internal_sync_trigger(self, game_id, trigger_type):
        """接收来自 GameSyncHandler 的回调 (无改动)"""
        game = next((g for g in self.game_manager.config_manager.get_games() if g['id'] == game_id), None)
        if trigger_type == "sync_start" and game:
            threading.Thread(target=self.perform_sync, args=(game, False), daemon=True).start()
        elif trigger_type == "pending_close":
            self.app_callback(game_id, "status_update", "等待游戏关闭...")

    def get_latest_cloud_version(self, game):
        """获取云端最新版本的时间戳 (无改动)"""
        if not self.s3_handler: return 0
        prefix = f"{game['cloud_folder']}/versions/"
        bucket = self.game_manager.config_manager.get_credentials()['bucket_name']
        try:
            response = self.s3_handler.s3_client.list_objects_v2(Bucket=bucket, Prefix=prefix, Delimiter='/')
            versions = [int(p['Prefix'].split('/')[-2]) for p in response.get('CommonPrefixes', [])]
            return max(versions) if versions else 0
        except Exception: return 0
    
    def _get_latest_local_mtime(self, local_path):
        """获取本地文件夹中所有文件的最新修改时间"""
        try:
            return max(os.path.getmtime(os.path.join(root, f)) for root, _, files in os.walk(local_path) for f in files)
        except (ValueError, FileNotFoundError):
            return 0 # 文件夹为空或不存在

    def perform_sync(self, game, is_manual=False):
        """
        核心智能同步逻辑。
        is_manual: True表示由用户点击“同步”按钮触发，False表示由系统自动触发。
        """
        game_id = game['id']
        self.app_callback(game_id, "sync_start", "检查状态...")
        
        local_path = self.game_manager.denormalize_path(game)
        if not (local_path and os.path.isdir(local_path)):
            # 自动同步时，如果本地不存在则忽略；手动同步时，提示用户
            if is_manual:
                self.app_callback(game_id, "error", "本地存档不存在")
            return

        latest_local_time = self._get_latest_local_mtime(local_path)
        latest_cloud_time = self.get_latest_cloud_version(game)

        # 决策树
        if is_manual:
            # 手动同步: 弹出冲突对话框让用户选择
            if latest_cloud_time > latest_local_time + 60: # 云端明显更新 (60秒缓冲)
                self.app_callback(game_id, "conflict", game)
            else: # 本地较新或时间相近，直接上传
                self.upload_save(game)
        else: # 自动同步 (首次启动检查或游戏后)
            if latest_local_time > latest_cloud_time + 5: # 本地文件更新了 (5秒缓冲)
                logging.info(f"Auto-sync for '{game['name']}': Local is newer. Uploading.")
                self.upload_save(game)
            else:
                logging.info(f"Auto-sync for '{game['name']}': No changes detected. Skipping.")
                # 恢复到监控状态
                self.app_callback(game_id, "status_update", "监控中" if game.get('exe_path') else "待命")

    def upload_save(self, game):
        """执行上传存档的逻辑 (无改动)"""
        game_id = game['id']; local_path = self.game_manager.denormalize_path(game)
        self.app_callback(game_id, "sync_start", "上传中...")
        bucket = self.game_manager.config_manager.get_credentials()['bucket_name']
        ts = int(time.time()); prefix = f"{game['cloud_folder']}/versions/{ts}/"
        
        success = True; uploaded_count = 0
        try:
            for root, _, files in os.walk(local_path):
                for file in files:
                    local_file = os.path.join(root, file)
                    rel_path = os.path.relpath(local_file, local_path).replace(os.sep, '/')
                    cloud_key = f"{prefix}{rel_path}"
                    _s, _m = self.s3_handler.upload_file(bucket, local_file, cloud_key)
                    if not _s: success = False; break
                    uploaded_count += 1
                if not success: break
        except Exception as e:
            logging.error(f"Error during file walk/upload for '{game['name']}': {e}")
            success = False

        if success and uploaded_count > 0:
            self._cleanup_old_versions(game)
            self.app_callback(game_id, "sync_success", f"上传成功 @ {time.strftime('%H:%M')}")
        elif success and uploaded_count == 0:
            self.app_callback(game_id, "status_update", "本地文件夹为空")
        else: 
            self.app_callback(game_id, "sync_fail", "上传失败")

    def download_latest_save(self, game):
        """执行下载最新版本存档的逻辑 (无改动)"""
        game_id = game['id']; local_path = self.game_manager.denormalize_path(game)
        self.app_callback(game_id, "sync_start", "检查云端...")
        cloud_latest_ts = self.get_latest_cloud_version(game)
        if cloud_latest_ts == 0:
            self.app_callback(game_id, "error", "云端无存档可下载"); return

        self.app_callback(game_id, "sync_start", "下载中...")
        bucket = self.game_manager.config_manager.get_credentials()['bucket_name']
        prefix = f"{game['cloud_folder']}/versions/{cloud_latest_ts}/"
        
        try:
            # 使用 S3Handler 中更健壮的 download_folder 方法
            success, msg = self.s3_handler.download_folder(bucket, prefix, local_path)
            if success:
                self.app_callback(game_id, "sync_success", f"恢复成功 @ {time.strftime('%H:%M')}")
            else:
                self.app_callback(game_id, "sync_fail", msg)

        except Exception as e:
            logging.error(f"Download failed for '{game['name']}': {e}")
            self.app_callback(game_id, "sync_fail", "下载失败")

    def _cleanup_old_versions(self, game):
        """清理旧的云端版本，只保留最新的3个 (无改动)"""
        prefix = f"{game['cloud_folder']}/versions/"
        bucket = self.game_manager.config_manager.get_credentials()['bucket_name']
        try:
            response = self.s3_handler.s3_client.list_objects_v2(Bucket=bucket, Prefix=prefix, Delimiter='/')
            versions = sorted([int(p['Prefix'].split('/')[-2]) for p in response.get('CommonPrefixes', [])])
            if len(versions) > 3:
                for ts in versions[:-3]:
                    logging.info(f"Cleaning up old version {ts} for '{game['name']}'")
                    self.s3_handler.delete_folder(bucket, f"{prefix}{ts}/")
        except Exception as e:
            logging.warning(f"Failed to cleanup old versions for '{game['name']}': {e}")