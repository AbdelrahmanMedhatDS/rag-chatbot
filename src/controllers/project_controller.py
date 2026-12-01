import os

from .base_controller import BaseController


class ProjectController(BaseController):
    def get_project_path(self, project_id: str):
        root = os.path.realpath(self.files_dir_path)
        path = os.path.realpath(os.path.join(root, project_id))
        if os.path.dirname(path) != root:
            raise ValueError("Invalid project directory")
        os.makedirs(path, exist_ok=True)
        return path
