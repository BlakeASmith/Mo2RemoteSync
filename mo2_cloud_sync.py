"""
MO2 Simple Cloud Sync Plugin
Install via MO2 GUI (or drop into <MO2_ROOT>/plugins/mo2_cloud_sync.py).
Settings stored natively inside MO2 (no external mo2_sync.conf needed).

Model:
  - Mods: Ensure non-excluded mods exist on remote (rclone copy --ignore-existing).
          Already-present/changed remote mods left as-is. No mod changes pushed from secondary.
  - Saves: Manual trigger only. Inspect local vs remote timestamps, user picks Push or Pull.
"""

import os
import subprocess
import uuid
import getpass
from typing import List

try:
    import mobase
except ImportError:
    raise RuntimeError("This plugin must be loaded inside Mod Organizer 2.")

try:
    from PyQt6.QtGui import QIcon
    from PyQt6.QtWidgets import (
        QApplication,
        QCheckBox,
        QDialog,
        QFormLayout,
        QHBoxLayout,
        QLabel,
        QLineEdit,
        QMenu,
        QMessageBox,
        QPlainTextEdit,
        QPushButton,
        QTreeView,
        QVBoxLayout,
    )
    from PyQt6.QtCore import Qt
except ImportError:
    from PyQt5.QtGui import QIcon
    from PyQt5.QtWidgets import (
        QApplication,
        QCheckBox,
        QDialog,
        QFormLayout,
        QHBoxLayout,
        QLabel,
        QLineEdit,
        QMenu,
        QMessageBox,
        QPlainTextEdit,
        QPushButton,
        QTreeView,
        QVBoxLayout,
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

    def _build_ui(self):
        layout = QVBoxLayout(self)

        remote_val = self._organizer.pluginSetting(self._plugin_name, "remote_uri") or ""
        if not remote_val:
            remote_val = self._default_remote_uri()
            self._organizer.setPluginSetting(self._plugin_name, "remote_uri", remote_val)
        auto_hooks = bool(self._organizer.pluginSetting(self._plugin_name, "auto_sync_saves"))

        form = QFormLayout()
        self.remote_edit = QLineEdit(str(remote_val))
        self.remote_edit.setPlaceholderText("s3:my-bucket/prefix (rclone remote)")

        form.addRow("Remote URI (rclone):", self.remote_edit)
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

    def _save_ui_config(self):
        remote = self.remote_edit.text().strip()
        auto_hooks = self.auto_hooks_cb.isChecked()
        self._organizer.setPluginSetting(self._plugin_name, "remote_uri", remote)
        self._organizer.setPluginSetting(self._plugin_name, "auto_sync_saves", auto_hooks)
        return remote

    def _get_left_panel_selected_mods(self) -> List[str]:
        all_mods = set(self._organizer.modList().allMods())
        parent = self.parentWidget()
        if parent is None:
            parent = QApplication.activeWindow()
        if parent is None:
            return []
        mod_view = parent.findChild(QTreeView, "modList")
        if mod_view is None or mod_view.selectionModel() is None:
            return []
        selected: List[str] = []
        for idx in mod_view.selectionModel().selectedRows(0):
            name = idx.data()
            if name and name in all_mods:
                selected.append(name)
        return selected

    def _set_selected_mods_nosync(self, exclude: bool):
        selected = self._get_left_panel_selected_mods()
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
                cleaned = "\n".join(
                    ln for ln in notes.splitlines() if "[nosync]" not in ln.lower()
                ).strip()
                mod.setNotes(cleaned)
                self._append_log(f"Included: {mod_name}")

    def _append_log(self, text: str):
        self.log.appendPlainText(text)

    def _run_cmd(self, cmd: List[str]):
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True)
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

        mods_dir = self._organizer.modsPath()
        mod_list = self._organizer.modList()
        exclude_args: List[str] = []
        skipped: List[str] = []

        for mod_name in mod_list.allMods():
            mod = mod_list.getMod(mod_name)
            if mod is None:
                continue
            notes = (mod.notes() or "").lower()
            if "[nosync]" in notes:
                exclude_args.extend(["--exclude", f"/{mod_name}/**"])
                skipped.append(mod_name)

        cmd = [
            "rclone",
            "copy",
            mods_dir,
            f"{remote}/mods",
            "--ignore-existing",
            "--fast-list",
            "--transfers",
            "8",
        ] + exclude_args

        self._append_log("=== Ensure Mods on Remote (skipping existing) ===")
        if skipped:
            self._append_log(f"Excluded via [nosync] note: {', '.join(skipped)}")
        self._run_cmd(cmd)

    def _check_aws_credentials(self):
        remote = self._save_ui_config()
        self._append_log("=== Checking AWS / Remote Credentials ===")
        self._append_log("1) aws sts get-caller-identity:")
        self._run_cmd(["aws", "sts", "get-caller-identity"])
        if remote:
            self._append_log(f"2) rclone lsd {remote} --max-depth 1:")
            self._run_cmd(["rclone", "lsd", remote, "--max-depth", "1"])
        else:
            self._append_log("Set Remote URI above to also test rclone bucket access.\n")

    def _create_remote_bucket(self):
        remote = self._save_ui_config()
        if not remote:
            QMessageBox.warning(self, "Missing Remote", "Set Remote URI first (e.g. s3:my-bucket/prefix).")
            return
        self._append_log(f"=== Ensuring Remote Bucket/Prefix Exists: {remote} ===")
        self._run_cmd(["rclone", "mkdir", remote])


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
        profiles_dir = os.path.join(self._organizer.basePath(), "profiles")
        if direction == "pull":
            cmd = ["rclone", "copy", f"{remote}/profiles", profiles_dir, "--include", "*/saves/**", "--update"]
        else:
            cmd = ["rclone", "copy", profiles_dir, f"{remote}/profiles", "--include", "*/saves/**", "--update"]
        try:
            subprocess.run(cmd, capture_output=True, text=True)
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
        selected = [
            idx.data()
            for idx in mod_view.selectionModel().selectedRows(0)
            if idx.data() in all_mods
        ]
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
                cleaned = "\n".join(
                    ln for ln in notes.splitlines() if "[nosync]" not in ln.lower()
                ).strip()
                mod.setNotes(cleaned)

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
            mobase.PluginSetting(
                "auto_sync_saves",
                "Auto-pull saves before launch and auto-push saves after exit (--update)",
                True,
            ),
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