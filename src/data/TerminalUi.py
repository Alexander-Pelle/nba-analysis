from typing import Any


class TerminalUI:
    """Terminal output formatting"""
    
    # Symbols
    ARROW = "→"
    CHECK = "✓"
    WARNING = "⚠"
    
    # Separator styles
    SEP_HEAVY = "="
    SEP_LIGHT = "-"
    
    def __init__(self, width: int = 70):
        self.width = width
    
    def header(self, text: str, sep: str = SEP_HEAVY) -> None:
        """Print a major section header."""
        print(f"\n{sep * self.width}")
        print(text)
        print(f"{sep * self.width}")
    
    def subheader(self, text: str, sep: str = SEP_LIGHT) -> None:
        """Print a subsection header."""
        print(f"\n{text}")
        print(f"{sep * self.width}")
    
    def section(self, text: str) -> None:
        """Print a section divider."""
        print(f"\n{self.SEP_HEAVY * self.width}")
        print(text)
        print(f"{self.SEP_HEAVY * self.width}")
    
    def status(self, text: str, indent: int = 0) -> None:
        """Print a status message"""
        prefix = "  " * indent
        print(f"{prefix}{self.ARROW} {text}")
    
    def success(self, text: str, indent: int = 0) -> None:
        """Print a success message"""
        prefix = "  " * indent
        print(f"{prefix}{self.CHECK} {text}")
    
    def warning(self, text: str, indent: int = 0) -> None:
        """Print a warning message."""
        prefix = "  " * indent
        print(f"{prefix}{self.WARNING} {text}")
    
    def info(self, text: str, indent: int = 0) -> None:
        """Print an informational message."""
        prefix = "  " * indent
        print(f"{prefix}{text}")
    
    def detail(self, key: str, value: Any, indent: int = 0) -> None:
        """Print a key-value detail."""
        prefix = "  " * indent
        print(f"{prefix}- {key}: {value}")
    
    def retry(self, attempt: int, max_attempts: int, error: str) -> None:
        """Print a retry message."""
        print(f"    [retry {attempt}/{max_attempts}] Error: {error[:100]}")
    
    def completion(self, text: str) -> None:
        """Print a completion banner."""
        print(f"\n{self.SEP_HEAVY * self.width}")
        print(f"{self.CHECK} {text}")
        print(f"{self.SEP_HEAVY * self.width}")