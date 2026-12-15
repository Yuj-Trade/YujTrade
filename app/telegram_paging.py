def paginate_lines(lines: list[str], limit: int = 3800) -> list[str]:
    chunks: list[str] = []
    current: list[str] = []
    current_length = 0
    for line in lines:
        if len(line) > limit:
            raise ValueError(f"line exceeds paging limit: {len(line)} > {limit}")
        extra = len(line) if not current else len(line) + 1
        if current and current_length + extra > limit:
            chunks.append("\n".join(current))
            current = [line]
            current_length = len(line)
        else:
            current.append(line)
            current_length += extra
    if current:
        chunks.append("\n".join(current))
    return chunks
