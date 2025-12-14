"""Configuration management for the application."""
import json
import os
from typing import Any, Dict


class Config:
    """Manages application configuration with persistence to JSON file."""
    
    DEFAULT_CONFIG = {
        "inactivity_timeout": 5.0,
        "deletion_mode": "character",
        "deletion_speed": 0.05,
        "font_family": "Courier New",
        "font_size": 16,
        "theme": "dark",
        "sound_enabled": True,
        "visual_warning": True,
        "fullscreen_mode": False,
        "undo_enabled": False,
        "auto_save_interval": 30,
        "show_statistics": True,
        "motivation_mode": True
    }
    
    def __init__(self, config_path: str = "config.json"):
        """
        Initialize configuration manager.
        
        Args:
            config_path: Path to the JSON configuration file
        """
        self.config_path = config_path
        self.settings = self.load()
    
    def load(self) -> Dict[str, Any]:
        """
        Load configuration from JSON file.
        
        Returns:
            Dictionary containing configuration settings
        """
        if os.path.exists(self.config_path):
            try:
                with open(self.config_path, 'r') as f:
                    loaded_config = json.load(f)
                # Merge with defaults to ensure all keys exist
                config = self.DEFAULT_CONFIG.copy()
                config.update(loaded_config)
                return config
            except (json.JSONDecodeError, IOError) as e:
                print(f"Error loading config: {e}. Using defaults.")
                return self.DEFAULT_CONFIG.copy()
        else:
            # Create default config file
            self.save(self.DEFAULT_CONFIG)
            return self.DEFAULT_CONFIG.copy()
    
    def save(self, settings: Dict[str, Any] = None) -> None:
        """
        Save configuration to JSON file.
        
        Args:
            settings: Settings dictionary to save. If None, saves current settings.
        """
        if settings is None:
            settings = self.settings
        
        try:
            with open(self.config_path, 'w') as f:
                json.dump(settings, f, indent=2)
        except IOError as e:
            print(f"Error saving config: {e}")
    
    def get(self, key: str, default: Any = None) -> Any:
        """
        Get a configuration value.
        
        Args:
            key: Configuration key
            default: Default value if key doesn't exist
            
        Returns:
            Configuration value
        """
        return self.settings.get(key, default)
    
    def set(self, key: str, value: Any) -> None:
        """
        Set a configuration value and save to file.
        
        Args:
            key: Configuration key
            value: Value to set
        """
        self.settings[key] = value
        self.save()
    
    def update(self, settings: Dict[str, Any]) -> None:
        """
        Update multiple configuration values at once.
        
        Args:
            settings: Dictionary of settings to update
        """
        self.settings.update(settings)
        self.save()
    
    def reset_to_defaults(self) -> None:
        """Reset all settings to default values."""
        self.settings = self.DEFAULT_CONFIG.copy()
        self.save()
