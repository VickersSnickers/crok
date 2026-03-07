import numpy as np
import re
import sys
import os

class Eresult:
    def __init__(self):
        self.file: str = ""
        self.total_tokens: int = 0
        self.mean_entropy: float = 0.0
        self.zscore_cut: float = 0.0
        self.outliers = []
        self.scanner = FastEntropyScanner()

    def scan(self, path: str):
        return self.scanner.scan_file(path)

    def scan_content(self, content: str, path_hint: str = ""):
        """Scan in-memory content (e.g. from git show). Same return shape as scan()."""
        return self.scanner.scan_content(content, path_hint)

class FastEntropyScanner:
    def __init__(self, window_size=32, min_token_length=12):
        self.window_size = window_size
        self.min_token_length = min_token_length
        self.patterns = [
            re.compile(r'\b(?:[A-Za-z0-9+/]{4}){6,}(?:==|=)?\b'),       # base64
            re.compile(r'\b[A-Za-z0-9_-]{20,}\b'),                      # url-safe base64 / tokens
            re.compile(r'\b[a-fA-F0-9]{32,}\b'),                        # hex hashes
            re.compile(r'\b[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[1-5][0-9a-fA-F]{3}-[89abAB][0-9a-fA-F]{3}-[0-9a-fA-F]{12}\b')
        ]

    def fast_entropy(self, byte_array):
        """Calculates Shannon entropy using vectorized NumPy operations."""
        # np.bincount is exceptionally fast for counting integer occurrences (0-255 for bytes)
        counts = np.bincount(byte_array)
        
        # Isolate non-zero counts to avoid log2(0) warnings/errors
        counts = counts[counts > 0]
        
        # Vectorized probability and entropy math
        probabilities = counts / len(byte_array)
        entropy = -np.sum(probabilities * np.log2(probabilities))
        return entropy

    def fast_sliding_window(self, text):
        """Uses NumPy stride tricks for zero-copy memory sliding windows."""
        # Convert string directly to a 1D array of 8-bit integers (ASCII/UTF-8 bytes)
        arr = np.frombuffer(text.encode('utf-8'), dtype=np.uint8)
        
        if len(arr) <= self.window_size:
            return self.fast_entropy(arr)
            
        # Create zero-copy sliding windows
        # Shape becomes (N - window_size + 1, window_size)
        windows = np.lib.stride_tricks.sliding_window_view(arr, self.window_size)
        
        # Apply the fast_entropy calculation across the rows (axis=1)
        entropies = np.apply_along_axis(self.fast_entropy, 1, windows)
        
        return np.max(entropies)

    def _scan_lines(self, lines: list, path_hint: str):
        """
        Common logic: scan a list of lines (1-based line numbers).
        Returns (path_hint, all_entropies, mean_e, dynamic_threshold, outliers)
        or (path_hint, np.array([]), 0.0, 0.0, []) if fewer than 2 token results.
        """
        results = []
        for line_num, line in enumerate(lines, 1):
            clean_line = line.strip()
            tokens = []
            for p in self.patterns:
                tokens.extend(p.findall(line))
            for token in tokens:
                max_e = self.fast_sliding_window(token)
                results.append({
                    "line_num": line_num,
                    "token": token,
                    "entropy": max_e,
                })

        if len(results) < 2:
            return path_hint, np.array([]), 0.0, 0.0, []

        all_entropies = np.array([r["entropy"] for r in results])
        mean_e = np.mean(all_entropies)
        std_e = np.std(all_entropies)
        
        # Dynamic threshold: Mean + 2 Standard Deviations (with a floor of 3.8)
        dynamic_threshold = float(np.maximum(mean_e + (2 * std_e), 3.8))
        outliers = [r for r in results if r["entropy"] >= dynamic_threshold]
        return path_hint, all_entropies, float(mean_e), dynamic_threshold, outliers

    def scan_file(self, filepath):
        """Scans a file using NumPy for both token analysis and Z-score calculations."""
        try:
            with open(filepath, "r", encoding="utf-8") as f:
                lines = f.readlines()
        except Exception as e:
            print(f"Error reading {filepath}: {e}")
            return filepath, np.array([]), 0.0, 0.0, []
        return self._scan_lines(lines, filepath)

    def scan_content(self, content: str, path_hint: str = ""):
        """
        Same as scan_file but for in-memory content (e.g. from git show).
        content: full file text; path_hint: path for reporting.
        Returns (path_hint, all_entropies, mean_e, dynamic_threshold, outliers).
        """
        if not content:
            return path_hint, np.array([]), 0.0, 0.0, []
        lines = content.split("\n")
        if lines and lines[-1] == "" and content.endswith("\n"):
            lines = lines[:-1]
        return self._scan_lines(lines, path_hint)