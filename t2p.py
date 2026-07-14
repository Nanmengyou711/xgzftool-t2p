import os
import re
import sys
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm

# ------------------ 路径工具 ------------------
def get_base_dir():
    """获取 exe 或脚本所在目录，确保资源路径正确"""
    if getattr(sys, 'frozen', False):
        # 打包后，sys.executable 是 exe 路径
        return os.path.dirname(sys.executable)
    else:
        return os.path.dirname(os.path.abspath(__file__))

# ------------------ 解析函数 ------------------
def parse_decklist(txt_path):
    """
    解析卡组文本文件，返回 (卡组名称, 卡图路径列表)。
    支持异画标记 ◇，自动展开数量。
    """
    with open(txt_path, 'r', encoding='utf-8') as f:
        lines = f.readlines()

    deck_name = "deck"
    cards_raw = []          # 存放 (数量, 编码字段)
    section = None

    for idx, line in enumerate(lines, start=1):
        line = line.strip()
        if not line or line.startswith('#'):
            continue

        if line.startswith('Name:'):
            deck_name = line.split(':', 1)[1].strip()
        elif line.startswith('Skill:'):
            skill_str = line.split(':', 1)[1].strip()
            code_field = skill_str.split(' ', 1)[0] if skill_str else ''
            if code_field:
                cards_raw.append((1, code_field))
            else:
                print(f"警告：第 {idx} 行 Skill 格式异常: {line}")
        elif line.startswith('Cards:'):
            section = 'cards'
        elif section == 'cards':
            parts = line.split(' ', 2)
            if len(parts) >= 2:
                try:
                    qty = int(parts[0])
                except ValueError:
                    print(f"警告：第 {idx} 行数量不是数字: {line}")
                    continue
                code_field = parts[1]
                if code_field:
                    cards_raw.append((qty, code_field))
                else:
                    print(f"警告：第 {idx} 行编码为空: {line}")
            else:
                print(f"警告：第 {idx} 行格式不完整: {line}")

    # 展开数量并映射为图片路径
    expanded_paths = []
    base_dir = get_base_dir()   # img 文件夹在 exe 同级目录
    for qty, code_field in cards_raw:
        pure_code = code_field[1:] if code_field.startswith('◇') else code_field

        # 匹配标准格式：系列-编号|稀有度  例如 BP01-031|CR
        match = re.match(r'([A-Za-z0-9]+)-(\d+)\|([A-Za-z]+)', pure_code)
        if match:
            set_code, number, rarity = match.groups()
            filename = f"{number}-{rarity}.png"
        else:
            # 容错：没有稀有度信息的情况（例如 ZY-010）
            if '-' in pure_code:
                set_code, rest = pure_code.split('-', 1)
                num_match = re.match(r'(\d+)', rest)
                if num_match:
                    number = num_match.group(1)
                    filename = f"{number}.png"
                else:
                    print(f"无法识别的编码（缺少编号）: {code_field}")
                    continue
            else:
                print(f"无法识别的编码（缺少连字符）: {code_field}")
                continue

        img_path = os.path.join(base_dir, 'img', set_code, filename)
        for _ in range(qty):
            expanded_paths.append(img_path)

    return deck_name, expanded_paths


# ------------------ PDF生成函数（可调间距） ------------------
def generate_pdf(deck_name, img_paths, output_dir,
                 card_gap_h=5,    # 水平卡片间距(mm)
                 card_gap_v=5):   # 垂直卡片间距(mm)
    """
    生成 A4 竖版 PDF，每页 3×3，卡片真实尺寸 63mm×88mm。
    卡片间保留空白，方便裁剪。
    """
    # 清理卡组名称中不能作为文件名的字符
    safe_name = re.sub(r'[\\/*?:"<>|]', "_", deck_name)
    output_path = os.path.join(output_dir, f"{safe_name}.pdf")
    page_w, page_h = A4
    card_w_mm, card_h_mm = 63.0, 88.0
    cols, rows = 3, 3

    total_w_mm = cols * card_w_mm + (cols - 1) * card_gap_h
    total_h_mm = rows * card_h_mm + (rows - 1) * card_gap_v

    if total_w_mm > 210 or total_h_mm > 297:
        print("错误：间距过大，超出 A4 范围，请减小间距。")
        return

    margin_left = (210 - total_w_mm) / 2 * mm
    margin_bottom = (297 - total_h_mm) / 2 * mm

    c = canvas.Canvas(output_path, pagesize=A4)

    for i, img_path in enumerate(img_paths):
        page_idx = i % (cols * rows)
        if page_idx == 0 and i > 0:
            c.showPage()

        col = page_idx % cols
        row = page_idx // rows

        x = margin_left + col * (card_w_mm + card_gap_h) * mm
        y = (page_h - margin_bottom
             - (row + 1) * card_h_mm * mm
             - row * card_gap_v * mm)

        if os.path.exists(img_path):
            c.drawImage(img_path, x, y,
                        width=card_w_mm * mm, height=card_h_mm * mm,
                        preserveAspectRatio=True, mask='auto')
        else:
            c.setFillColorRGB(1, 0, 0)
            c.rect(x, y, card_w_mm * mm, card_h_mm * mm)
            c.setFont("Helvetica", 7)
            c.drawString(x+2, y+2, "Missing: " + os.path.basename(img_path))

    c.save()
    print(f"PDF 已生成：{output_path}")


# ------------------ 主程序（双击运行） ------------------
if __name__ == '__main__':
    base_dir = get_base_dir()
    txt_file = os.path.join(base_dir, "Cards.txt")

    if not os.path.exists(txt_file):
        print(f"错误：找不到 {txt_file}，请将卡组文件命名为 Cards.txt 并放在程序同目录下。")
        input("按回车键退出...")
        sys.exit(1)

    print("正在读取卡组数据...")
    name, paths = parse_decklist(txt_file)

    if not paths:
        print("警告：没有解析到任何卡片，PDF 将为空。")

    print(f"卡组名称：{name}，卡片总数：{len(paths)}")
    print("正在生成 PDF，请稍候...")
    generate_pdf(name, paths, output_dir=base_dir, card_gap_h=1, card_gap_v=1)

    input("生成完毕！按回车键退出...")