# src/game_manager.py
import os
import uuid
import logging

class GameManager:
    def __init__(self, config_manager):
        self.config_manager = config_manager
        
        # 健壮的路径变量系统
        user_profile = os.path.expanduser('~')
        self.user_path_vars = {
            "<APPDATA_LOCALLOW>": os.path.join(user_profile, 'AppData', 'LocalLow'),
            "<APPDATA_LOCAL>": os.path.join(user_profile, 'AppData', 'Local'),
            "<APPDATA_ROAMING>": os.path.join(user_profile, 'AppData', 'Roaming'),
            "<USERDOCS>": os.path.join(user_profile, 'Documents'),
            "<SAVEDGAMES>": os.path.join(user_profile, 'Saved Games'),
            "<USERPROFILE>": user_profile, 
        }
        self.sorted_vars = sorted(self.user_path_vars.items(), key=lambda item: len(item[1]), reverse=True)

    def _get_game_name_from_exe(self, exe_path):
        return os.path.splitext(os.path.basename(exe_path))[0]

    def _normalize_path(self, save_path, exe_path):
        save_path = os.path.normpath(save_path)
        exe_dir = os.path.normpath(os.path.dirname(exe_path))

        if save_path.lower().startswith(exe_dir.lower()):
            return "RELATIVE", os.path.relpath(save_path, exe_dir)

        for var, full_path in self.sorted_vars:
            if full_path and save_path.lower().startswith(full_path.lower()):
                return "VARIABLE", save_path.replace(full_path, var, 1)

        return "ABSOLUTE", save_path

    def denormalize_path(self, game_info):
        path_type = game_info['save_path']['type']
        path_value = game_info['save_path']['value']

        if path_type == "ABSOLUTE": return path_value
        if path_type == "RELATIVE":
            if not os.path.exists(game_info['exe_path']): return None
            return os.path.join(os.path.dirname(game_info['exe_path']), path_value)
        if path_type == "VARIABLE":
            for var, full_path in self.sorted_vars:
                if path_value.startswith(var):
                    return path_value.replace(var, full_path, 1)
        return None

    def add_game(self, game_name, exe_path, save_path):
        """
        处理添加新游戏的逻辑。
        game_name 是必填项，exe_path 是可选项。
        """
        if not game_name:
            return False, "游戏名称不能为空。", None
        if not os.path.isdir(save_path):
            return False, "指定的存档路径不是一个有效文件夹。", None
        if exe_path and not exe_path.endswith('.exe'):
            return False, "选择的启动程序不是有效的.exe文件。", None

        display_name = game_name
        cloud_folder_name = ""

        # 根据有无exe，决定命名和文件夹策略
        if exe_path:
            # 策略1: 有EXE，使用基于EXE的重名检查
            base_game_name = self._get_game_name_from_exe(exe_path)
            # 用户可能修改了自动填充的名称，所以我们以用户最终输入的为准
            conflicting_games_count = sum(1 for g in self.config_manager.get_games() if g.get('exe_path') and self._get_game_name_from_exe(g['exe_path']) == base_game_name)
            if conflicting_games_count > 0:
                display_name = f"{game_name} ({conflicting_games_count + 1})"
            cloud_folder_name = display_name.replace(" ", "_").replace("(", "").replace(")", "")

        else:
            # 策略2: 无EXE，使用UUID确保云端文件夹唯一
            # 检查手动输入的名称是否重复，并提示用户（也可以自动加后缀）
            existing_names = [g['name'] for g in self.config_manager.get_games()]
            if display_name in existing_names:
                # 简单处理：不允许重名
                return False, f"已存在名为 '{display_name}' 的游戏，请使用一个不同的名称。", None
            cloud_folder_name = f"manual_save_{str(uuid.uuid4())[:8]}"

        path_type, normalized_save_path_value = self._normalize_path(save_path, exe_path)

        new_game_info = {
            "id": str(uuid.uuid4()),
            "name": display_name,
            "exe_path": exe_path, # 如果没有，这里会是空字符串
            "save_path": {"type": path_type, "value": normalized_save_path_value},
            "cloud_folder": cloud_folder_name,
            "enabled": True,
        }

        self.config_manager.add_game(new_game_info)
        logging.info(f"Game '{display_name}' added. Cloud folder: '{cloud_folder_name}'")
        return True, f"游戏 '{display_name}' 添加成功！", new_game_info

    def remove_game(self, game_id_to_remove):
        games = self.config_manager.get_games()
        updated_games = [game for game in games if game['id'] != game_id_to_remove]
        if len(updated_games) < len(games):
            self.config_manager.config['games'] = updated_games
            self.config_manager.save_local_config()
            return True
        return False