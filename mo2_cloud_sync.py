"""
MO2 Simple Cloud Sync Plugin
Install via MO2 GUI (or drop into <MO2_ROOT>/plugins/mo2_cloud_sync.py).
Settings stored natively inside MO2 (no external mo2_sync.conf needed).
"""

import os
import subprocess
import uuid
import getpass
import json
import urllib.request
import zipfile
import configparser
from typing import List

try:
    import mobase
except ImportError:
    raise RuntimeError("This plugin must be loaded inside Mod Organizer 2.")

try:
    from PyQt6.QtGui import QIcon
    from PyQt6.QtWidgets import (
        QApplication, QCheckBox, QComboBox, QDialog, QFormLayout,
        QHBoxLayout, QLabel, QLineEdit, QMenu, QMessageBox,
        QPlainTextEdit, QPushButton, QTreeView, QVBoxLayout,
    )
    from PyQt6.QtCore import Qt
except ImportError:
    from PyQt5.QtGui import QIcon
    from PyQt5.QtWidgets import (
        QApplication, QCheckBox, QComboBox, QDialog, QFormLayout,
        QHBoxLayout, QLabel, QLineEdit, QMenu, QMessageBox,
        QPlainTextEdit, QPushButton, QTreeView, QVBoxLayout,
    )
    from PyQt5.QtCore import Qt


class SimpleCloudSyncDialog(QDialog):
    def __init__(self, organizer: mobase.IOrganizer, plugin_name: str, parent=None):
        super().__init__(parent)
        self._organizer = organizer
        self._plugin_name = plugin_name
        self._profile_name = organizer.profile().name() if organizer.profile() else "default"
        self.setWindowTitle("Simple Cloud Sync")
        self.resize(520, 420)
        self._build_ui()

    def _default_remote_uri(self) -> str:
        user = "".join(c for c in getpass.getuser().lower() if c.isalnum()) or "user"
        short_id = uuid.uuid4().hex[:8]
        return f"s3:mo2-sync-{user}-{short_id}/{self._profile_name.lower().replace(' ', '-')}"

    def _find_aws_config_paths(self) -> List[str]:
        candidates = [
            os.path.expanduser("~/.aws/config"),
            os.path.expandvars(r"%USERPROFILE%\.aws\config"),
            r"Z:\home\deck\.aws\config",
        ]
        home_z = r"Z:\home"
        if os.path.isdir(home_z):
            try:
                for entry in os.listdir(home_z):
                    p = os.path.join(home_z, entry, ".aws", "config")
                    if p not in candidates:
                        candidates.append(p)
            except OSError:
                pass
        return [p for p in candidates if os.path.isfile(p)]

    def _discover_linux_aws_profiles(self) -> List[tuple]:
        fifo_candidates = [
            os.path.expanduser("~/.aws/aws_profiles.fifo"),
            r"Z:\home\deck\.aws\aws_profiles.fifo",
        ]
        for fp in fifo_candidates:
            if not os.path.exists(fp):
                continue
            try:
                with open(fp, "r", encoding="utf-8") as f:
                    items = json.loads(f.read())
                if isinstance(items, list) and items:
                    return [
                        (
                            str(it.get("name", "")),
                            str(it.get("config_path", "")),
                            str(it.get("region", "us-west-2")),
                            bool(it.get("has_credential_process", False)),
                        )
                        for it in items
                        if it.get("name")
                    ]
            except Exception:
                continue

        found, seen = [], set()
        for cfg_path in self._find_aws_config_paths():
            cp = configparser.ConfigParser()
            try:
                cp.read(cfg_path, encoding="utf-8")
            except Exception:
                continue
            for sec in cp.sections():
                name = sec[8:].strip() if sec.startswith("profile ") else sec.strip()
                if not name or name in seen:
                    continue
                seen.add(name)
                found.append((name, cfg_path, cp.get(sec, "region", fallback="us-west-2").strip(), cp.has_option(sec, "credential_process")))
        return found

    def _build_ui(self):
        layout = QVBoxLayout(self)
        remote_val = self._organizer.pluginSetting(self._plugin_name, "remote_uri") or ""
        if not remote_val:
            remote_val = self._default_remote_uri()
            self._organizer.setPluginSetting(self._plugin_name, "remote_uri", remote_val)
        saved_profile = self._organizer.pluginSetting(self._plugin_name, "aws_profile") or ""
        aws_key = self._organizer.pluginSetting(self._plugin_name, "aws_access_key") or ""
        aws_secret = self._organizer.pluginSetting(self._plugin_name, "aws_secret_key") or ""
        aws_region = self._organizer.pluginSetting(self._plugin_name, "aws_region") or "us-west-2"
        auto_hooks = bool(self._organizer.pluginSetting(self._plugin_name, "auto_sync_saves"))

        form = QFormLayout()
        self.remote_edit = QLineEdit(str(remote_val))
        self.remote_edit.setPlaceholderText("s3:my-bucket/prefix (rclone remote)")

        self.profile_combo = QComboBox()
        self.profile_combo.addItem("(none / use keys below)", ("", "", aws_region, False))
        self._discovered_profiles = self._discover_linux_aws_profiles()
        select_idx = 0
        for i, info in enumerate(self._discovered_profiles, start=1):
            pname, _cfg, _reg, has_proc = info
            tag = " [Roles Anywhere / Linux]" if has_proc else ""
            self.profile_combo.addItem(f"{pname}{tag}", info)
            if pname == saved_profile:
                select_idx = i
        self.profile_combo.setCurrentIndex(select_idx)
        self.profile_combo.currentIndexChanged.connect(self._on_profile_changed)

        self.key_edit = QLineEdit(str(aws_key))
        self.key_edit.setPlaceholderText("AKIA...")
        self.secret_edit = QLineEdit(str(aws_secret))
        self.secret_edit.setEchoMode(QLineEdit.EchoMode.Password if hasattr(QLineEdit, "EchoMode") else QLineEdit.Password)
        self.region_edit = QLineEdit(str(aws_region))
        self.region_edit.setPlaceholderText("us-west-2")

        form.addRow("Remote URI (rclone):", self.remote_edit)
        form.addRow("Linux AWS Profile:", self.profile_combo)
        form.addRow("AWS Access Key:", self.key_edit)
        form.addRow("AWS Secret Key:", self.secret_edit)
        form.addRow("AWS Region:", self.region_edit)
        layout.addLayout(form)

        self.auto_hooks_cb = QCheckBox("Auto-sync saves on game launch (pull) / exit (push)")
        self.auto_hooks_cb.setChecked(auto_hooks)
        layout.addWidget(self.auto_hooks_cb)

        excl_row = QHBoxLayout()
        btn_add_excl = QPushButton("Exclude Selected (Left Panel)")
        btn_add_excl.clicked.connect(lambda: self._set_selected_mods_nosync(True))
        btn_rem_excl = QPushButton("Include Selected (Left Panel)")
        btn_rem_excl.clicked.connect(lambda: self._set_selected_mods_nosync(False))
        excl_row.addWidget(btn_add_excl)
        excl_row.addWidget(btn_rem_excl)
        layout.addLayout(excl_row)

        btn_mods_push = QPushButton("Ensure Mods on Remote (skip existing)")
        btn_mods_push.clicked.connect(self._ensure_mods_on_remote)
        layout.addWidget(btn_mods_push)

        btn_check_aws = QPushButton("Check AWS / Remote Credentials")
        btn_check_aws.clicked.connect(self._check_aws_credentials)
        layout.addWidget(btn_check_aws)

        btn_create_bucket = QPushButton("Create Remote Bucket / Prefix (if missing)")
        btn_create_bucket.clicked.connect(self._create_remote_bucket)
        layout.addWidget(btn_create_bucket)

        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        layout.addWidget(QLabel("Output:"))
        layout.addWidget(self.log)
        btn_copy_log = QPushButton("Copy Output to Clipboard")
        btn_copy_log.clicked.connect(lambda: QApplication.clipboard().setText(self.log.toPlainText()))
        layout.addWidget(btn_copy_log)

    def _on_profile_changed(self, idx: int):
        info = self.profile_combo.itemData(idx)
        if not isinstance(info, tuple) or len(info) < 4:
            return
        pname, cfg_path, pregion, _has_proc = info
        if pregion:
            self.region_edit.setText(str(pregion))
        self._organizer.setPluginSetting(self._plugin_name, "aws_profile", str(pname or ""))
        self._organizer.setPluginSetting(self._plugin_name, "aws_config_file", str(cfg_path or ""))

    def _save_ui_config(self) -> str:
        remote = self.remote_edit.text().strip()
        info = self.profile_combo.currentData() if hasattr(self, "profile_combo") else None
        pname = info[0] if isinstance(info, tuple) and len(info) >= 1 else ""
        cfg_path = info[1] if isinstance(info, tuple) and len(info) >= 2 else ""
        self._organizer.setPluginSetting(self._plugin_name, "remote_uri", remote)
        self._organizer.setPluginSetting(self._plugin_name, "aws_profile", str(pname or ""))
        self._organizer.setPluginSetting(self._plugin_name, "aws_config_file", str(cfg_path or ""))
        self._organizer.setPluginSetting(self._plugin_name, "aws_access_key", self.key_edit.text().strip())
        self._organizer.setPluginSetting(self._plugin_name, "aws_secret_key", self.secret_edit.text().strip())
        self._organizer.setPluginSetting(self._plugin_name, "aws_region", self.region_edit.text().strip() or "us-west-2")
        self._organizer.setPluginSetting(self._plugin_name, "auto_sync_saves", bool(self.auto_hooks_cb.isChecked()))
        return remote

    def _load_bridged_creds(self) -> dict:
        candidates = [
            os.path.expanduser("~/.aws/cloudpc_creds.fifo"),
            r"Z:\home\deck\.aws\cloudpc_creds.fifo",
            os.path.expanduser("~/.aws/cloudpc_creds.json"),
            r"Z:\home\deck\.aws\cloudpc_creds.json",
        ]
        for path in candidates:
            if not os.path.exists(path):
                continue
            try:
                with open(path, "r", encoding="utf-8") as f:
                    data = json.loads(f.read())
                if data.get("AccessKeyId") and data.get("SecretAccessKey"):
                    return data
            except Exception:
                continue

        selected_info = self.profile_combo.currentData() if hasattr(self, "profile_combo") else None
        profile_name = selected_info[0] if isinstance(selected_info, tuple) and selected_info else ""
        if profile_name and os.name == "nt":
            try:
                out = subprocess.check_output(
                    ["aws", "configure", "export-credentials", "--profile", profile_name, "--format", "process"],
                    text=True, stderr=subprocess.DEVNULL, timeout=15,
                )
                data = json.loads(out)
                if data.get("AccessKeyId") and data.get("SecretAccessKey"):
                    return data
            except Exception:
                pass
            for cp_path in [os.path.expanduser("~/.aws/credentials"), os.path.expandvars(r"%USERPROFILE%\.aws\credentials")]:
                if not os.path.isfile(cp_path):
                    continue
                cp = configparser.ConfigParser()
                try:
                    cp.read(cp_path, encoding="utf-8")
                    if cp.has_section(profile_name):
                        ak = cp.get(profile_name, "aws_access_key_id", fallback="").strip()
                        sk = cp.get(profile_name, "aws_secret_access_key", fallback="").strip()
                        st = cp.get(profile_name, "aws_session_token", fallback="").strip()
                        if ak and sk:
                            return {"AccessKeyId": ak, "SecretAccessKey": sk, "SessionToken": st}
                except Exception:
                    continue
        return {}

    def _rclone_env(self) -> dict:
        env = os.environ.copy()
        key = self.key_edit.text().strip() or env.get("AWS_ACCESS_KEY_ID", "").strip()
        secret = self.secret_edit.text().strip() or env.get("AWS_SECRET_ACCESS_KEY", "").strip()
        token = env.get("AWS_SESSION_TOKEN", "").strip()
        if not (key and secret):
            bridged = self._load_bridged_creds()
            if bridged:
                key = bridged.get("AccessKeyId", "").strip()
                secret = bridged.get("SecretAccessKey", "").strip()
                token = bridged.get("SessionToken", "").strip()
        region = self.region_edit.text().strip() or env.get("AWS_DEFAULT_REGION", "").strip() or env.get("AWS_REGION", "").strip() or "us-west-2"
        if key and secret:
            env["RCLONE_CONFIG_S3_TYPE"] = "s3"
            env["RCLONE_CONFIG_S3_PROVIDER"] = "AWS"
            env["RCLONE_CONFIG_S3_ACCESS_KEY_ID"] = key
            env["RCLONE_CONFIG_S3_SECRET_ACCESS_KEY"] = secret
            env["RCLONE_CONFIG_S3_REGION"] = region
            env["RCLONE_CONFIG_S3_LOCATION_CONSTRAINT"] = region
            env["RCLONE_CONFIG_S3_LOCATION_CONSTRAINT"] = region
            env["RCLONE_CONFIG_S3_LOCATION_CONSTRAINT"] = region
            env["AWS_ACCESS_KEY_ID"] = key
            env["AWS_SECRET_ACCESS_KEY"] = secret
            env["AWS_DEFAULT_REGION"] = region
            if token:
                env["RCLONE_CONFIG_S3_SESSION_TOKEN"] = token
                env["AWS_SESSION_TOKEN"] = token
        return env

    def _set_selected_mods_nosync(self, exclude: bool):
        main_window = self.parent()
        if main_window is None:
            return
        mod_view = main_window.findChild(QTreeView, "modList")
        if mod_view is None or mod_view.selectionModel() is None:
            return
        all_mods = set(self._organizer.modList().allMods())
        selected = [idx.data() for idx in mod_view.selectionModel().selectedRows(0) if idx.data() in all_mods]
        if not selected:
            self._append_log("No mods selected in MO2 left panel.")
            return
        for mod_name in selected:
            mod = self._organizer.modList().getMod(mod_name)
            if mod is None:
                continue
            notes = mod.notes() or ""
            if exclude:
                if "[nosync]" not in notes.lower():
                    mod.setNotes(f"{notes}\n[nosync]".strip())
                self._append_log(f"Excluded: {mod_name}")
            else:
                mod.setNotes("\n".join(ln for ln in notes.splitlines() if "[nosync]" not in ln.lower()).strip())
                self._append_log(f"Included: {mod_name}")

    def _rclone_bin(self) -> str:
        exe = os.path.join(self._organizer.basePath(), "tools", "rclone.exe")
        return exe if os.path.isfile(exe) else ""

    def _ensure_rclone(self) -> str:
        exe = self._rclone_bin()
        if exe:
            return exe
        tools_dir = os.path.join(self._organizer.basePath(), "tools")
        os.makedirs(tools_dir, exist_ok=True)
        exe = os.path.join(tools_dir, "rclone.exe")
        self._append_log("Downloading portable rclone.exe (one-time setup)...")
        QApplication.processEvents()
        api = "https://api.github.com/repos/rclone/rclone/releases/latest"
        req = urllib.request.Request(api, headers={"User-Agent": "MO2-SimpleCloudSync"})
        data = json.loads(urllib.request.urlopen(req, timeout=30).read().decode())
        asset = next(a for a in data["assets"] if a["name"].endswith("windows-amd64.zip"))
        zpath = os.path.join(tools_dir, "rclone-win.zip")
        urllib.request.urlretrieve(asset["browser_download_url"], zpath)
        with zipfile.ZipFile(zpath) as zf:
            for name in zf.namelist():
                if name.endswith("/rclone.exe"):
                    with zf.open(name) as src, open(exe, "wb") as out:
                        out.write(src.read())
                    break
        os.remove(zpath)
        self._append_log(f"Installed: {exe}\n")
        return exe

    def _append_log(self, text: str):
        self.log.appendPlainText(text)
        try:
            open(r"Z:\tmp\mo2_cloud_sync.log" if os.name == "nt" else "/tmp/mo2_cloud_sync.log", "a", encoding="utf-8").write(text + "\n")
        except Exception:
            pass

    def _run_cmd(self, cmd: List[str]):
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, env=self._rclone_env())
            if proc.stdout:
                self._append_log(proc.stdout.strip())
            if proc.stderr:
                self._append_log(proc.stderr.strip())
            self._append_log(f"[exit {proc.returncode}]\n")
        except Exception as exc:
            self._append_log(f"[ERROR] {exc}\n")

    def _ensure_mods_on_remote(self):
        remote = self._save_ui_config()
        if not remote:
            QMessageBox.warning(self, "Missing Remote", "Set Remote URI first.")
            return
        rclone = self._ensure_rclone()
        mods_dir = self._organizer.modsPath()
        mod_list = self._organizer.modList()
        exclude_args, skipped = [], []
        for mod_name in mod_list.allMods():
            mod = mod_list.getMod(mod_name)
            if mod and "[nosync]" in (mod.notes() or "").lower():
                exclude_args.extend(["--exclude", f"/{mod_name}/**"])
                skipped.append(mod_name)
        cmd = [rclone, "copy", mods_dir, f"{remote}/mods", "--ignore-existing", "--fast-list", "--transfers", "8"] + exclude_args
        self._append_log("=== Ensure Mods on Remote (skipping existing) ===")
        if skipped:
            self._append_log(f"Excluded via [nosync] note: {', '.join(skipped)}")
        self._run_cmd(cmd)

    def _check_aws_credentials(self):
        remote = self._save_ui_config()
        try:
            rclone = self._ensure_rclone()
        except Exception as exc:
            self._append_log(f"[ERROR] Failed to install rclone.exe: {exc}\n")
            return
        self._append_log("=== Checking Remote Credentials ===")
        if remote:
            self._append_log(f"rclone lsd {remote} --max-depth 1:")
            self._run_cmd([rclone, "lsd", remote, "--max-depth", "1"])
        else:
            self._append_log("Set Remote URI above to test bucket access.\n")

    def _create_remote_bucket(self):
        remote = self._save_ui_config()
        if not remote:
            QMessageBox.warning(self, "Missing Remote", "Set Remote URI first (e.g. s3:my-bucket/prefix).")
            return
        try:
            rclone = self._ensure_rclone()
        except Exception as exc:
            self._append_log(f"[ERROR] Failed to install rclone.exe: {exc}\n")
            return
        self._append_log(f"=== Ensuring Remote Bucket/Prefix Exists: {remote} ===")
        self._run_cmd([rclone, "mkdir", remote])


class SimpleCloudSyncPlugin(mobase.IPluginTool):
    def __init__(self):
        super().__init__()
        self._organizer = None

    def init(self, organizer: mobase.IOrganizer) -> bool:
        self._organizer = organizer
        self._organizer.onAboutToRun(self._on_about_to_run)
        self._organizer.onFinishedRun(self._on_finished_run)
        self._organizer.onUserInterfaceInitialized(self._on_ui_init)
        return True

    def _sync_saves(self, direction: str):
        if not bool(self._organizer.pluginSetting(self.name(), "auto_sync_saves")):
            return
        remote = (self._organizer.pluginSetting(self.name(), "remote_uri") or "").strip()
        if not remote:
            return
        exe = os.path.join(self._organizer.basePath(), "tools", "rclone.exe")
        if not os.path.isfile(exe):
            return
        env = os.environ.copy()
        key = (self._organizer.pluginSetting(self.name(), "aws_access_key") or "").strip() or env.get("AWS_ACCESS_KEY_ID", "").strip()
        secret = (self._organizer.pluginSetting(self.name(), "aws_secret_key") or "").strip() or env.get("AWS_SECRET_ACCESS_KEY", "").strip()
        region = (self._organizer.pluginSetting(self.name(), "aws_region") or "us-west-2").strip()
        if key and secret:
            env["RCLONE_CONFIG_S3_TYPE"] = "s3"
            env["RCLONE_CONFIG_S3_PROVIDER"] = "AWS"
            env["RCLONE_CONFIG_S3_ACCESS_KEY_ID"] = key
            env["RCLONE_CONFIG_S3_SECRET_ACCESS_KEY"] = secret
            env["RCLONE_CONFIG_S3_REGION"] = region
            env["RCLONE_CONFIG_S3_LOCATION_CONSTRAINT"] = region
            env["RCLONE_CONFIG_S3_LOCATION_CONSTRAINT"] = region
        profiles_dir = os.path.join(self._organizer.basePath(), "profiles")
        cmd = [exe, "copy", f"{remote}/profiles", profiles_dir, "--include", "*/saves/**", "--update"] if direction == "pull" else [exe, "copy", profiles_dir, f"{remote}/profiles", "--include", "*/saves/**", "--update"]
        try:
            subprocess.run(cmd, capture_output=True, text=True, env=env)
        except Exception:
            pass

    def _on_about_to_run(self, app_name: str) -> bool:
        self._sync_saves("pull")
        return True

    def _on_finished_run(self, app_name: str, exit_code: int):
        self._sync_saves("push")

    def _on_ui_init(self, main_window):
        mod_view = main_window.findChild(QTreeView, "modList")
        if mod_view is None:
            return
        self._mod_view = mod_view
        mod_view.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        mod_view.customContextMenuRequested.connect(self._on_modlist_context_menu)

    def _on_modlist_context_menu(self, pos):
        mod_view = getattr(self, "_mod_view", None)
        if mod_view is None or mod_view.selectionModel() is None:
            return
        all_mods = set(self._organizer.modList().allMods())
        selected = [idx.data() for idx in mod_view.selectionModel().selectedRows(0) if idx.data() in all_mods]
        if not selected:
            return
        menu = QMenu(mod_view)
        act_excl = menu.addAction("Simple Cloud Sync: Exclude ([nosync])")
        act_incl = menu.addAction("Simple Cloud Sync: Include (remove [nosync])")
        chosen = menu.exec(mod_view.viewport().mapToGlobal(pos)) if hasattr(menu, "exec") else menu.exec_(mod_view.viewport().mapToGlobal(pos))
        if chosen == act_excl:
            self._set_mods_nosync(selected, True)
        elif chosen == act_incl:
            self._set_mods_nosync(selected, False)

    def _set_mods_nosync(self, selected: List[str], exclude: bool):
        for mod_name in selected:
            mod = self._organizer.modList().getMod(mod_name)
            if mod is None:
                continue
            notes = mod.notes() or ""
            if exclude:
                if "[nosync]" not in notes.lower():
                    mod.setNotes(f"{notes}\n[nosync]".strip())
            else:
                mod.setNotes("\n".join(ln for ln in notes.splitlines() if "[nosync]" not in ln.lower()).strip())

    def name(self) -> str:
        return "SimpleCloudSync"

    def author(self) -> str:
        return "User"

    def description(self) -> str:
        return "Ensure mods on remote (rclone) and auto-sync saves on launch/exit."

    def version(self) -> mobase.VersionInfo:
        return mobase.VersionInfo(1, 0, 0, mobase.ReleaseType.FINAL)

    def settings(self) -> List[mobase.PluginSetting]:
        return [
            mobase.PluginSetting("remote_uri", "rclone remote URI (e.g. s3:my-bucket/prefix)", ""),
            mobase.PluginSetting("aws_profile", "Auto-detected Linux AWS profile name", ""),
            mobase.PluginSetting("aws_config_file", "Path to AWS config file", ""),
            mobase.PluginSetting("aws_access_key", "AWS Access Key ID", ""),
            mobase.PluginSetting("aws_secret_key", "AWS Secret Access Key", ""),
            mobase.PluginSetting("aws_region", "AWS Region", "us-west-2"),
            mobase.PluginSetting("auto_sync_saves", "Auto-pull saves before launch and auto-push saves after exit (--update)", True),
        ]

    def displayName(self) -> str:
        return "Simple Cloud Sync"

    def tooltip(self) -> str:
        return "Ensure mods on remote and manually sync saves."

    def icon(self) -> QIcon:
        return QIcon()

    def display(self):
        dlg = SimpleCloudSyncDialog(self._organizer, self.name(), self._parentWidget())
        dlg.exec() if hasattr(dlg, "exec") else dlg.exec_()


def createPlugin() -> mobase.IPlugin:
    return SimpleCloudSyncPlugin()
