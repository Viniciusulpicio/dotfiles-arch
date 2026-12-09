import os
import subprocess
from gi.repository import GObject, Nautilus


class EditVideoTrimmerExtension(GObject.GObject, Nautilus.MenuProvider):
    def get_file_items(self, *args):
        files = args[-1]
        if len(files) != 1:
            return ()

        file_info = files[0]
        if file_info.get_uri_scheme() != "file" or file_info.is_directory():
            return ()

        mime = file_info.get_mime_type() or ""
        if not mime.startswith("video/"):
            return ()

        item = Nautilus.MenuItem(
            name="EditVideoTrimmer::Edit",
            label="Editar",
            tip="Cortar vídeo no Video Trimmer",
        )
        item.connect("activate", self._on_edit, file_info)
        return (item,)

    def _on_edit(self, _menu, file_info):
        location = file_info.get_location()
        if not location:
            return
        path = location.get_path()
        if not path:
            return
        subprocess.Popen(
            [os.path.expanduser("~/.local/bin/edit-video.sh"), path],
            start_new_session=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
