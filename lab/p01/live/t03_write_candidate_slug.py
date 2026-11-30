def slugify(text: str) -> str:
    text = text.lower()
    parts = []
    in_separator = False

    for character in text:
        if "a" <= character <= "z" or "0" <= character <= "9":
            parts.append(character)
            in_separator = False
        elif parts and not in_separator:
            parts.append("-")
            in_separator = True

    if parts and parts[-1] == "-":
        parts.pop()

    return "".join(parts)
