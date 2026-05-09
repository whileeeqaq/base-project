import os
import json
import re
from pathlib import Path
from openai import OpenAI #这里上面都是需要导入的库

#创建你得ai客户端
client = OpenAI(
    api_key="你的api——key",
    base_url="https://api.deepseek.com"
)

MODE = "expand"#jiegou:对知识关键点建目录。expand：对每个.md文件进行深入
INBOX = Path("/知识库/输入源")
MD_INBOX= Path('/知识库/整理后笔记')
NOTES = Path("/知识库/整理后笔记")
LOG_FILE = Path("processed.log")
LOG_FILE_MD = Path("processed_md.log")

NOTES.mkdir(exist_ok=True)


# 读取已处理记录
if LOG_FILE.exists():
    processed = set(LOG_FILE.read_text(encoding="utf-8").splitlines())
else:
    processed = set()

# 读取md文件已处理记录
if LOG_FILE_MD.exists():
    expand_file = set(LOG_FILE_MD.read_text(encoding="utf-8").splitlines())
else:
    expand_file = set()


INDEX_FILE = Path("concept_index.json")

#判断文件是否重复
if INDEX_FILE.exists():
    concept_index = json.loads(INDEX_FILE.read_text(encoding="utf-8"))
else:
    concept_index = {}
#用moc做主题每个知识点的导航
def build_moc():
    moc_map = {}

    for title, path in concept_index.items():
        parts = str(path).split(os.sep)

        # 用父概念归类
        if len(parts) > 1:
            parent = parts[-2]
        else:
            parent = "root"

        moc_map.setdefault(parent, []).append(title)

    for parent, items in moc_map.items():
        file_path = NOTES / parent / "MOC.md"

        md = f"# {parent} 知识地图\n\n"

        for i in items:
            md += f"- [[{i}]]\n"

        file_path.parent.mkdir(exist_ok=True)
        file_path.write_text(md, encoding="utf-8")

    print("✅ MOC 已生成")

#处理非法字符
def safe_filename(name):
    return re.sub(r'[\\/:*?"<>|]', "_", name)


#获取文件名字
def get_existing(title):
    return concept_index.get(title)

#创建每个主题的文件夹
def save_folder(title):
    print(f"正在创建:{title},文件夹")
    folder = NOTES / title
    folder.mkdir(parents=True,exist_ok=True)
    return Path(folder)

    
#保存主页及所属子集
def save_main(title, content, children, relations, meta, path):
    file = path / f"{safe_filename(title)}.md"

    links = "\n".join([f"- [[{c['title']}]]" for c in children])

    # relations结构化
    relations_md = f"""
      ## 关系网络
      - 前置知识: {', '.join(relations.get('prerequisites', []))}
      - 相关概念: {', '.join(relations.get('related', []))}
      - 上位概念: {relations.get('parent_concept', '')}
      - 子概念: {', '.join(relations.get('child_concepts', []))}
      """

    # meta写入 YAML（关键！Dataview用）
    meta_md = f"""---
     level: {meta.get('level','')}
     type: {meta.get('type','')}
     importance: {meta.get('importance',0)}
     ---
     """

    md = f"""{meta_md}
      # {title}

      ## 概念说明
     {content}

    {relations_md}

    ## 核心知识点
    {links}
   """

    file.write_text(md, encoding="utf-8")

#保存子集md文件
def save_md(title, content, parent, path,related=None):
    if title in concept_index:
        print(f"⏭ 已存在概念: {title}")
        return

    file = path / f"{safe_filename(title)}.md"

    md =  f"""---
      parent: {parent}
      related: {related or []}
      type: sub_concept
      ---

     # {title}

     ## 属于
     [[{parent}]]

     ## 内容
     {content}
     """

    file.write_text(md, encoding="utf-8")
    concept_index[title] = str(file)

    INDEX_FILE.write_text(
        json.dumps(concept_index, ensure_ascii=False, indent=2),
        encoding="utf-8"
    )

#写入文件操作日志
def save_log(path):
    if MODE == 'jiegou':
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(str(path) + "\n")
       #这个是关键知识点的深入文件日志     
    elif MODE == 'expand':
        with open(LOG_FILE_MD, "a", encoding="utf-8") as f:
            f.write(str(path) + "\n")
#核心数据获取功能
def process(file):
    print(f'程序正在处理🔄:{file.name}')
    content = file.read_text(encoding="utf-8")

    prompt = f"""
    你是一个兼具“工程经验”和“研究深度”的知识专家。

    目标：
    让知识可以被理解、检索、拆分，并能构建知识网络。

    要求：

   【主概念】
   - 解决什么问题
   - 在知识体系中的位置

   【每个关键知识点必须包含】

   1. 定义（准确但易懂）
   2. 核心原理（逻辑解释）
   3. 直觉理解
   4. 实际应用
   5. 常见误区
   6. 深入解释（不过度理论化）

  【必须输出结构关系】

  relations:
  - prerequisites（前置知识）
  - related（相关概念）
  - parent_concept（上位概念）
  - child_concepts（子概念）

  【必须标注元信息】

  meta:
  - level: beginner / intermediate / advanced
  - type: concept / method / system
  - importance: 1-5

  【children结构增强】

  每个children必须包含：
  - title
  - content
  - key_points（要点）
  - use_cases（应用场景）

  ⚠ 风格：
  - 清晰 > 高级感
  - 可理解 > 学术感
 - 不允许空话

 ⚠ 禁止：
 - 不要 [[链接]]
 - 不要总结性废话

 输出 JSON：
 {{
  "main": {{
    "title": "",
    "content": ""
  }},
  "children": [],
  "relations": {{
    "prerequisites": [],
    "related": [],
    "parent_concept": "",
    "child_concepts": []
  }},
  "meta": {{
    "level": "",
    "type": "",
    "importance": 0
   }}
 }}

 内容：
 {content}
  """
    
    res = client.chat.completions.create(
        model="deepseek-v4-pro",
        messages=[{
            "role": "user",
            "content": prompt
        }],
        response_format={"type": "json_object"}
    )
     
    data = json.loads(res.choices[0].message.content)

    if "main" not in data:
       raise Exception("结构错误")

    main = data["main"]
    children = data.get("children", [])
    relations = data.get("relations", {})
    meta = data.get("meta", {})
    new_note = save_folder(main["title"])
    
    save_main(
    main["title"],
    main["content"],
    children,
    relations,
    meta,
    new_note
 )
    if not main.get("title"):
        print("❌ 空标题，跳过")
        return

    for c in children:
        related = list(set(
        [main["title"]] +
        [x["title"] for x in children]
    ))

        related.remove(c["title"])


        save_md(
        c["title"],
        c["content"],
        main['title'] ,
        new_note,
        related)

    save_log(str(file))
    processed.add(str(file))
    print(f"✅ 已处理: {file.name}")

#核心每个知识点深度内容
def expand_note(file):

    print(f"正在深化: {file.name}")

    content = file.read_text(encoding="utf-8")

    prompt = f'''
       你现在的任务不是拆分知识结构。

       而是：
       把当前知识节点真正讲透。

       要求：
       - 不要生成 children
       - 不要生成 relations
       - 不要做概括式总结
       - 要像高质量技术教程

       必须包含：
       1. 核心原理
       2. 直觉理解
       3. 底层机制
       4. 工程实践
       5. 示例
       6. 常见误区
       7. 与相近概念区别

      目标：
      让当前节点成为高密度知识卡片。

      内容：
      {content}
      '''
    res = client.chat.completions.create(
        model="deepseek-v4-pro",
        messages=[{
            "role": "user",
            "content": prompt
        }]
    )
     
    data = res.choices[0].message.content

    new_content = f"""

       ---

       ## 深度解析

      {data}
      """
    file.write_text(content + new_content, encoding="utf-8")
    save_log(str(file))
    expand_file.add(str(file))
    print(f"✅ 已处理: {file.name}")

def main():
    if  MODE=='jiegou':
        for f in INBOX.rglob("*"):
            if f.is_file() and f.suffix in [".txt", ".md"]:
                if str(f) in processed:
                    print(f"⏭ 已跳过: {f.name}")
                    continue
                process(f)
    elif MODE=='expand': 
        for f in MD_INBOX.rglob("*"):
            dirname=f.name
            md_filepath = MD_INBOX / dirname
            for f in md_filepath.rglob("*"):
                if f.is_file() and f.suffix in [".md"]:
                    if str(f) in expand_file or f.name in ['MOC.md',dirname+'.md']:
                        print(f"⏭ 已跳过: {f.name}")
                        continue
                    expand_note(f) 
                               
if __name__ == "__main__":
    main()
    if MODE == 'jiegou':
         build_moc()