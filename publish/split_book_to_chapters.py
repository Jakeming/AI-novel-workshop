import os
import re
from docx import Document

def cn_to_arabic(cn_str: str) -> int:
    """简易中文数字转阿拉伯数字，同时兼容纯数字字符串"""
    cn_map = {"零": 0, "一": 1, "二": 2, "三": 3, "四": 4, "五": 5,
              "六": 6, "七": 7, "八": 8, "九": 9, "十": 10}
    # 如果本身是纯数字直接返回
    if cn_str.isdigit():
        return int(cn_str)
    # 简单十几以内转换（适配常规小说）
    if len(cn_str) == 1:
        return cn_map[cn_str]
    elif cn_str == "十":
        return 10
    elif cn_str.startswith("十"):
        return 10 + cn_map[cn_str[1]]
    elif cn_str.endswith("十"):
        return cn_map[cn_str[0]] * 10
    else:
        return cn_map[cn_str[0]] * 10 + cn_map[cn_str[1]]

def split_book_to_chapters(input_file_path: str, output_dir: str):
    """
    将txt/word文档按章节分割，保存到指定目录，命名为「第X章_章节名.txt」
    :param input_file_path: 原始文档路径(txt/docx)
    :param output_dir: 输出文件夹路径（不存在自动创建）
    """
    # 创建输出目录
    os.makedirs(output_dir, exist_ok=True)

    # 1. 读取全文文本
    full_text = ""
    suffix = os.path.splitext(input_file_path)[1].lower()

    if suffix == ".txt":
        with open(input_file_path, "r", encoding="utf-8") as f:
            full_text = f.read()
    elif suffix == ".docx":
        doc = Document(input_file_path)
        paragraphs = [p.text.strip() for p in doc.paragraphs if p.text.strip()]
        full_text = "\n".join(paragraphs)
    else:
        raise Exception("仅支持 .txt / .docx 文件")

    # 2. 修复正则：兼容「第 141 章　夹击」前后空格、全角空格
    # 匹配格式：第 + 任意空格 + 数字/中文数字 + 任意空格 + 章 + 任意空格 + 章节标题
    chapter_pattern = re.compile(r"(第\s*([一二三四五六七八九十0-9]+)\s*章\s*([^\n]+))")
    matches = list(chapter_pattern.finditer(full_text))
    if not matches:
        raise Exception("文档未识别到任何章节，检查章节标题格式")

    # 3. 逐章截取并保存
    chapter_count = len(matches)
    for idx in range(chapter_count):
        match = matches[idx]
        full_chap_title = match.group(1).strip()   # 完整标题：第 141 章　夹击
        chap_num_str = match.group(2).strip()       # 章节数字：141
        chap_sub_name = match.group(3).strip()      # 章节副标题：夹击
        start_pos = match.start()

        # 下一章起点作为本章结束位置，最后一章取全文末尾
        if idx + 1 < chapter_count:
            end_pos = matches[idx + 1].start()
        else:
            end_pos = len(full_text)

        chapter_content = full_text[start_pos:end_pos].strip()
        # 数字转换
        chap_num = cn_to_arabic(chap_num_str)

        # 生成输出文件名（带章节名，清晰区分）
        safe_name = chap_sub_name.replace("\\", "").replace("/", "").replace("*", "").replace("?", "").replace("\"", "").replace("<", "").replace(">", "").replace("|", "")
        out_file_name = f"第{chap_num}章_{safe_name}.txt"
        out_file_path = os.path.join(output_dir, out_file_name)
        # 写入单章文件
        with open(out_file_path, "w", encoding="utf-8") as f:
            f.write(chapter_content)
        print(f"已生成：{out_file_name}")
    return chapter_count

if __name__ == "__main__":
    # ========== 这里修改你的路径 ==========
    INPUT_FILE = r"C:\Users\96364\Desktop\章节草稿\第二卷第141-150章细纲+正文.txt"
    OUTPUT_FOLDER = r"C:\Users\96364\Desktop\章节草稿\单章"
    # ======================================

    try:
        total = split_book_to_chapters(INPUT_FILE, OUTPUT_FOLDER)
        print(f"\n全部{total}个章节拆分完成！")
    except Exception as e:
        print(f"执行失败：{e}")