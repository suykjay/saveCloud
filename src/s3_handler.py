# src/s3_handler.py
import boto3
import logging
import os
from botocore.exceptions import NoCredentialsError, ClientError

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

class S3Handler:
    def __init__(self, endpoint_url, aws_access_key_id, aws_secret_access_key, region_name='us-east-1'):
        self.endpoint_url = endpoint_url
        self.aws_access_key_id = aws_access_key_id
        self.aws_secret_access_key = aws_secret_access_key
        self.region_name = region_name
        self.s3_client = None

    def connect(self):
        try:
            self.s3_client = boto3.client('s3', endpoint_url=self.endpoint_url, aws_access_key_id=self.aws_access_key_id, aws_secret_access_key=self.aws_secret_access_key, region_name=self.region_name)
            self.s3_client.list_buckets()
            return True, "连接成功！"
        except (NoCredentialsError, ClientError, Exception) as e:
            logging.error(f"S3 connection failed: {e}")
            return False, f"连接失败: {e}"

    def upload_file(self, bucket_name, file_path, object_name):
        if not self.s3_client: return False, "S3客户端未连接。"
        try:
            self.s3_client.upload_file(file_path, bucket_name, object_name)
            return True, "上传成功。"
        except Exception as e:
            logging.error(f"Failed to upload file '{file_path}': {e}")
            return False, f"上传失败: {e}"

    def download_file(self, bucket_name, object_name, file_path):
        if not self.s3_client: return False, "S3客户端未连接。"
        try:
            os.makedirs(os.path.dirname(file_path), exist_ok=True)
            self.s3_client.download_file(bucket_name, object_name, file_path)
            return True, "下载成功。"
        except ClientError as e:
            if e.response['Error']['Code'] == '404':
                return False, "云端文件不存在。"
            return False, f"下载失败: {e}"
        except Exception as e:
            logging.error(f"Failed to download file '{object_name}': {e}")
            return False, f"下载时发生未知错误: {e}"

    def list_objects(self, bucket_name, prefix):
        """列出指定前缀的所有对象"""
        if not self.s3_client: return []
        try:
            paginator = self.s3_client.get_paginator('list_objects_v2')
            pages = paginator.paginate(Bucket=bucket_name, Prefix=prefix)
            return [obj for page in pages for obj in page.get('Contents', [])]
        except Exception as e:
            logging.error(f"Failed to list objects with prefix '{prefix}': {e}")
            return []

    def delete_folder(self, bucket_name, folder_prefix):
        if not self.s3_client: return False, "S3客户端未连接。"
        if not folder_prefix.endswith('/'): folder_prefix += '/'
        
        objects_to_delete = self.list_objects(bucket_name, folder_prefix)
        if not objects_to_delete:
            return True, "云端无内容可删。"

        delete_keys = {'Objects': [{'Key': obj['Key']} for obj in objects_to_delete]}
        try:
            self.s3_client.delete_objects(Bucket=bucket_name, Delete=delete_keys)
            return True, "云端存档已删除。"
        except Exception as e:
            logging.error(f"Failed to delete folder '{folder_prefix}': {e}")
            return False, f"删除云端存档失败: {e}"

    # --- 新增下载文件夹功能 ---
    def download_folder(self, bucket_name, prefix, local_dir):
        """下载S3中的整个'文件夹'到本地"""
        if not self.s3_client: return False, "S3客户端未连接。"
        
        cloud_objects = self.list_objects(bucket_name, prefix)
        if not cloud_objects:
            return False, "云端未找到可下载的存档版本。"
            
        try:
            for obj in cloud_objects:
                obj_key = obj['Key']
                # 计算本地文件路径，移除前缀部分
                relative_path = os.path.relpath(obj_key, prefix)
                local_file_path = os.path.join(local_dir, relative_path)
                
                # 下载文件
                self.download_file(bucket_name, obj_key, local_file_path)
            return True, f"成功下载 {len(cloud_objects)} 个文件。"
        except Exception as e:
            logging.error(f"Error during folder download from '{prefix}': {e}")
            return False, f"下载存档时出错: {e}"