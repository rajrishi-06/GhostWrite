"""File handling operations for saving and loading text."""
import os
from datetime import datetime
from typing import Optional


class FileHandler:
    """Handles file I/O operations for text saving and loading."""
    
    def __init__(self, default_directory: str = "outputs"):
        """
        Initialize file handler.
        
        Args:
            default_directory: Default directory for saving files
        """
        self.default_directory = default_directory
        self._ensure_directory_exists(default_directory)
    
    def _ensure_directory_exists(self, directory: str) -> None:
        """
        Ensure a directory exists, creating it if necessary.
        
        Args:
            directory: Directory path to check/create
        """
        if not os.path.exists(directory):
            os.makedirs(directory, exist_ok=True)
    
    def generate_filename(self, extension: str = "txt", prefix: str = "writing") -> str:
        """
        Generate a timestamped filename.
        
        Args:
            extension: File extension without dot
            prefix: Filename prefix
            
        Returns:
            Generated filename
        """
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        return f"{prefix}_{timestamp}.{extension}"
    
    def save_text(self, text: str, filename: Optional[str] = None, 
                  directory: Optional[str] = None, extension: str = "txt") -> str:
        """
        Save text to a file.
        
        Args:
            text: Text content to save
            filename: Optional filename. If None, generates timestamped name
            directory: Optional directory. If None, uses default directory
            extension: File extension (default: txt)
            
        Returns:
            Full path to the saved file
        """
        if directory is None:
            directory = self.default_directory
        
        self._ensure_directory_exists(directory)
        
        if filename is None:
            filename = self.generate_filename(extension)
        elif not filename.endswith(f".{extension}"):
            filename = f"{filename}.{extension}"
        
        filepath = os.path.join(directory, filename)
        
        try:
            with open(filepath, 'w', encoding='utf-8') as f:
                f.write(text)
            return filepath
        except IOError as e:
            raise IOError(f"Failed to save file: {e}")
    
    def load_text(self, filepath: str) -> str:
        """
        Load text from a file.
        
        Args:
            filepath: Path to the file to load
            
        Returns:
            Text content from the file
        """
        try:
            with open(filepath, 'r', encoding='utf-8') as f:
                return f.read()
        except IOError as e:
            raise IOError(f"Failed to load file: {e}")
    
    def save_recovery(self, text: str, directory: str = "app/assets/sessions") -> str:
        """
        Save a recovery file (for auto-save and crash recovery).
        
        Args:
            text: Text content to save
            directory: Directory for recovery files
            
        Returns:
            Full path to the recovery file
        """
        return self.save_text(text, filename="recovery_autosave.txt", 
                             directory=directory, extension="txt")
    
    def list_session_files(self, directory: str = "app/assets/sessions") -> list:
        """
        List all session files in a directory.
        
        Args:
            directory: Directory to search
            
        Returns:
            List of filenames
        """
        if not os.path.exists(directory):
            return []
        
        files = [f for f in os.listdir(directory) 
                if f.endswith('.txt') or f.endswith('.md')]
        return sorted(files, reverse=True)  # Most recent first
    
    def delete_file(self, filepath: str) -> bool:
        """
        Delete a file.
        
        Args:
            filepath: Path to the file to delete
            
        Returns:
            True if successful, False otherwise
        """
        try:
            if os.path.exists(filepath):
                os.remove(filepath)
                return True
            return False
        except IOError:
            return False
