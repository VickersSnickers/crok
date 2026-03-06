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
    
    def scan(self, path:str):
        return self.scanner.scan_file(path)

class FastEntropyScanner:
    def __init__(self, window_size=16, min_token_length=12):
        self.window_size = window_size
        self.min_token_length = min_token_length
        self.token_pattern = re.compile(rf'[A-Za-z0-9+/=_-]{{{self.min_token_length},}}')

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

    def scan_file(self, filepath):
        """Scans a file using NumPy for both token analysis and Z-score calculations."""
        try:
            with open(filepath, 'r', encoding='utf-8') as f:
                lines = f.readlines()
        except Exception as e:
            print(f"Error reading {filepath}: {e}")
            return

        results = []
        
        for line_num, line in enumerate(lines, 1):
            clean_line = line.strip()
            tokens = self.token_pattern.findall(clean_line)
            
            for token in tokens:
                max_e = self.fast_sliding_window(token)
                results.append({
                    'line_num': line_num,
                    'token': token,
                    'entropy': max_e
                })

        if len(results) < 2:
            print("Not enough data to establish a baseline.")
            return

        # --- NumPy Vectorized Z-Score Calculation ---
        # Extract all entropies into a single NumPy array
        all_entropies = np.array([r['entropy'] for r in results])
        
        mean_e = np.mean(all_entropies)
        std_e = np.std(all_entropies)
        
        # Dynamic threshold: Mean + 2 Standard Deviations (with a floor of 3.5)
        dynamic_threshold = np.maximum(mean_e + (2 * std_e), 3.5)

        outliers = [r for r in results if r['entropy'] >= dynamic_threshold]
        return filepath, all_entropies, mean_e, dynamic_threshold, outliers