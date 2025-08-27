# src/config_manager.py
import keyring
import json
import os
import logging

SERVICE_NAME = "GameSaveManager"
CONFIG_FILE_NAME = "games_config.json"

class ConfigManager:
    def __init__(self, app_data_path):
        if not os.path.exists(app_data_path):
            os.makedirs(app_data_path)
        self.config_file_path = os.path.join(app_data_path, CONFIG_FILE_NAME)
        self.config = self._load_or_create_local_config()

    # --- 凭据管理 (已修复 TypeError) ---
    def save_credentials(self, endpoint, key_id, secret_key, bucket, region):
        keyring.set_password(SERVICE_NAME, "endpoint_url", endpoint)
        keyring.set_password(SERVICE_NAME, "aws_access_key_id", key_id)
        keyring.set_password(SERVICE_NAME, "aws_secret_access_key", secret_key)
        keyring.set_password(SERVICE_NAME, "bucket_name", bucket)
        keyring.set_password(SERVICE_NAME, "region_name", region)
        logging.info("Credentials saved securely.")

    def get_credentials(self):
        endpoint = keyring.get_password(SERVICE_NAME, "endpoint_url")
        key_id = keyring.get_password(SERVICE_NAME, "aws_access_key_id")
        secret_key = keyring.get_password(SERVICE_NAME, "aws_secret_access_key")
        bucket = keyring.get_password(SERVICE_NAME, "bucket_name")
        region = keyring.get_password(SERVICE_NAME, "region_name")
        
        if all([endpoint, key_id, secret_key, bucket, region]):
            return {
                "endpoint_url": endpoint, "aws_access_key_id": key_id,
                "aws_secret_access_key": secret_key, "bucket_name": bucket,
                "region_name": region
            }
        return None

    def clear_credentials(self):
        try:
            keyring.delete_password(SERVICE_NAME, "endpoint_url")
            keyring.delete_password(SERVICE_NAME, "aws_access_key_id")
            keyring.delete_password(SERVICE_NAME, "aws_secret_access_key")
            keyring.delete_password(SERVICE_NAME, "bucket_name")
            keyring.delete_password(SERVICE_NAME, "region_name")
            logging.info("Credentials cleared.")
        except Exception as e:
            logging.warning(f"Could not clear credentials: {e}")

    # --- 本地配置管理 (游戏列表等) ---
    def _load_or_create_local_config(self):
        if os.path.exists(self.config_file_path):
            try:
                with open(self.config_file_path, 'r', encoding='utf-8') as f:
                    return json.load(f)
            except (json.JSONDecodeError, IOError):
                pass
        
        logging.info(f"Config file not found or corrupted. Creating a new one at: {self.config_file_path}")
        default_config = self._create_default_config()
        self.config = default_config
        self.save_local_config()
        return default_config

    def save_local_config(self):
        try:
            with open(self.config_file_path, 'w', encoding='utf-8') as f:
                json.dump(self.config, f, indent=4, ensure_ascii=False)
        except IOError as e:
            logging.error(f"Error saving config file: {e}")

    def _create_default_config(self):
        return {"version": "1.1", "games": []}
    
    def get_games(self):
        return self.config.get("games", [])

    def add_game(self, game_info):
        self.config.setdefault("games", []).append(game_info)
        self.save_local_config()

    def remove_game(self, game_id_to_remove):
        games = self.config.get("games", [])
        updated_games = [game for game in games if game['id'] != game_id_to_remove]
        
        if len(updated_games) < len(games):
            self.config['games'] = updated_games
            self.save_local_config()
            return True
        return False