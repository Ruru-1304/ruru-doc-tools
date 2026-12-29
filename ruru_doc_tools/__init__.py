"""Prepare documents for a search or a language model, and check what the model says about them."""
from .chunks import chunks, markdown_chunks, pdf_lines, sections, split
from .quotes import differing_numbers, is_quoted, numbers, verify, word_overlap

__all__ = ["chunks", "markdown_chunks", "pdf_lines", "sections", "split", "differing_numbers", "is_quoted", "numbers", "verify",
           "word_overlap"]
__version__ = "0.1.0"
