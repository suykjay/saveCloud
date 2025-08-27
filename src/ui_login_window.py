# src/ui_login_window.py

import customtkinter as ctk
import threading
from s3_handler import S3Handler

class LoginWindow(ctk.CTkToplevel):
    """
    一个模態对话框，用于获取并验证S3凭据。
    """
    def __init__(self, master, callback_on_success):
        super().__init__(master)
        self.transient(master)
        self.title("连接到对象存储")
        # 增加高度以容纳新的Region字段
        self.geometry("450x400") 
        self.resizable(False, False)
        self.callback = callback_on_success

        self.grid_columnconfigure(0, weight=1)
        self.grid_columnconfigure(1, weight=2)

        # -- Widgets --
        self.label_endpoint = ctk.CTkLabel(self, text="Endpoint URL:")
        # 1. 修改Endpoint提示文本
        self.entry_endpoint = ctk.CTkEntry(self, placeholder_text="例如: https://s3.us-east-1.amazonaws.com")

        self.label_key_id = ctk.CTkLabel(self, text="Access Key ID:")
        self.entry_key_id = ctk.CTkEntry(self)

        self.label_secret_key = ctk.CTkLabel(self, text="Secret Access Key:")
        self.entry_secret_key = ctk.CTkEntry(self, show="*")

        self.label_bucket = ctk.CTkLabel(self, text="Bucket Name:")
        self.entry_bucket = ctk.CTkEntry(self, placeholder_text="用于存放存档的存储桶")
        
        # 2. 添加Region字段
        self.label_region = ctk.CTkLabel(self, text="Region:")
        self.entry_region = ctk.CTkEntry(self)
        self.entry_region.insert(0, "us-east-1") # 设置默认值

        self.connect_button = ctk.CTkButton(self, text="连接", command=self.on_connect_click)
        self.status_label = ctk.CTkLabel(self, text="", text_color="yellow")

        # -- Layout --
        self.label_endpoint.grid(row=0, column=0, padx=(20, 5), pady=10, sticky="e")
        self.entry_endpoint.grid(row=0, column=1, padx=(0, 20), pady=10, sticky="ew")

        self.label_key_id.grid(row=1, column=0, padx=(20, 5), pady=10, sticky="e")
        self.entry_key_id.grid(row=1, column=1, padx=(0, 20), pady=10, sticky="ew")

        self.label_secret_key.grid(row=2, column=0, padx=(20, 5), pady=10, sticky="e")
        self.entry_secret_key.grid(row=2, column=1, padx=(0, 20), pady=10, sticky="ew")
        
        self.label_bucket.grid(row=3, column=0, padx=(20, 5), pady=10, sticky="e")
        self.entry_bucket.grid(row=3, column=1, padx=(0, 20), pady=10, sticky="ew")
        
        self.label_region.grid(row=4, column=0, padx=(20, 5), pady=10, sticky="e")
        self.entry_region.grid(row=4, column=1, padx=(0, 20), pady=10, sticky="ew")

        self.connect_button.grid(row=5, column=0, columnspan=2, padx=20, pady=(20, 5), sticky="ew")
        self.status_label.grid(row=6, column=0, columnspan=2, padx=20, pady=5)

        self.grab_set()

    def on_connect_click(self):
        endpoint = self.entry_endpoint.get().strip()
        key_id = self.entry_key_id.get().strip()
        secret_key = self.entry_secret_key.get().strip()
        bucket = self.entry_bucket.get().strip()
        region = self.entry_region.get().strip() # 获取Region值

        # Region也是必填项
        if not all([endpoint, key_id, secret_key, bucket, region]):
            self.update_status("所有字段均为必填项！", "red")
            return
        
        if not endpoint.startswith('http://') and not endpoint.startswith('https://'):
            endpoint = f"https://{endpoint}"

        self.connect_button.configure(state="disabled", text="连接中...")
        self.update_status("正在尝试连接...", "yellow")

        # 将region传递给工作线程
        thread = threading.Thread(target=self._attempt_connection, args=(endpoint, key_id, secret_key, bucket, region))
        thread.daemon = True
        thread.start()

    # 3. 更新后端调用，加入region
    def _attempt_connection(self, endpoint, key_id, secret_key, bucket, region):
        s3 = S3Handler(endpoint, key_id, secret_key, region_name=region)
        is_connected, msg = s3.connect()

        if not is_connected:
            self.after(0, self.update_status, f"连接失败: {msg}", "red")
            self.after(0, self.reset_button)
            return

        bucket_ok, bucket_msg = s3.ensure_bucket_exists(bucket)
        if not bucket_ok:
            self.after(0, self.update_status, f"存储桶错误: {bucket_msg}", "red")
            self.after(0, self.reset_button)
            return
        
        credentials = {
            "endpoint_url": endpoint,
            "aws_access_key_id": key_id,
            "aws_secret_access_key": secret_key,
            "bucket_name": bucket,
            "region_name": region
        }
        self.after(0, self.on_login_success, credentials)

    def on_login_success(self, credentials):
        self.update_status("连接成功！", "green")
        if self.callback:
            self.callback(credentials)
        self.destroy()

    def update_status(self, message, color):
        self.status_label.configure(text=message, text_color=color)

    def reset_button(self):
        self.connect_button.configure(state="normal", text="连接")