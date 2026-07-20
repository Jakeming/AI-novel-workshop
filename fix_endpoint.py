"""Fix the parse-txt endpoint in publish/server.py"""
import re, ast

with open('publish/server.py', 'r', encoding='utf-8') as f:
    content = f.read()

# Remove any existing broken parse-txt endpoint
old_start = content.find('@publish_router.post("/parse-txt")')
while old_start >= 0:
    old_end = content.find('\n@', old_start + 1)
    if old_end < 0:
        old_end = len(content)
    content = content[:old_start] + content[old_end:]
    old_start = content.find('@publish_router.post("/parse-txt")')

# Find where to insert (before debug)
debug_pos = content.find('@publish_router.get("/debug")')

NL_CODE = 'chr(10)'
ZHANG_TITLE = 'r"^第\s*(\d+)\s*章"'

add_code = '''
    @publish_router.post("/parse-txt")
    def api_parse_txt(body: dict):
        """Parse TXT content into chapters. Accepts raw text."""
        import re as _re
        text = body.get("text", "")
        filepath = body.get("filepath", "")
        if filepath:
            from .tools.chapter_uploader import ChapterParser
            parser = ChapterParser(filepath)
            return {"chapters": parser.get_upload_list(), "count": len(parser.chapters)}
        if not text:
            return {"chapters": [], "count": 0, "error": "No text provided"}
        import re
        NL = chr(10)
        matches = list(re.finditer(r'^第\s*(\d+)\s*章', text, re.MULTILINE))
        if not matches:
            return {"chapters": [], "count": 0, "error": "No chapter markers found"}
        chapters = []
        for i, m in enumerate(matches):
            fch = int(m.group(1))
            body_start = m.end()
            body_end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
            block = text[body_start:body_end]
            # Extract title
            first_nl = text.find(NL, m.start())
            if first_nl > m.start():
                title_line = text[m.start():first_nl].strip()
            else:
                title_line = text[m.start():m.end()].strip()
            title = title_line.split(NL)[0].strip()
            if chr(31456) in title:
                title = title.split(chr(31456), 1)[-1].strip()
            # Split meta/body at "正文" marker
            lines_b = block.split(NL)
            body_parts = []
            found = False
            for line in lines_b:
                s = line.strip()
                if s == chr(27491) + chr(25991):
                    found = True
                    continue
                if found:
                    body_parts.append(line)
            body_str = NL.join(body_parts).strip() if found else block.strip()
            body_str = body_str.replace(chr(8212) * 2, " " + chr(8212) + " ")
            body_str = re.sub(r"\\n{3,}", NL + NL, body_str)
            chapters.append({
                "file_chapter": fch,
                "upload_chapter": fch,
                "title": title,
                "body": body_str.strip(),
                "word_count": len(re.findall(r'[\\u4e00-\\u9fbf]', body_str)),
            })
        return {"chapters": chapters, "count": len(chapters)}


'''

content = content[:debug_pos] + add_code + content[debug_pos:]

with open('publish/server.py', 'w', encoding='utf-8') as f:
    f.write(content)

ast.parse(content)
print('✅ parse-txt endpoint added, syntax OK')
