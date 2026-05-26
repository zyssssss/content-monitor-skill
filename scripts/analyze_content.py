#!/usr/bin/env python3
"""分析博主内容，生成主题总结和写作角度建议。

Usage: python3 analyze_content.py <platform> <filtered_json_file> <batch_tag> <timestamp> <account_name>

Output: JSON array of rows [[col1, col2, ...]]
"""
import json
import sys

def analyze_x(item):
    """Analyze an X tweet and return (topic, writing_angle)"""
    txt = (item.get('text', '') or '')[:300]
    title = txt[:150].replace('\n', ' ')
    likes = item.get('likes', 0)
    replies = item.get('replies', 0)
    rts = item.get('retweets', 0)
    views = item.get('views', 0)
    url = item.get('url', '')
    
    interaction = f'{likes}赞/{replies}评/{rts}转 views={views}'
    
    # Topic & angle analysis
    if 'Agent' in txt and ('传统' in txt or 'App' in txt or '应用' in txt):
        topic = 'AI Agent vs 传统应用 — 执行主体变化的产品范式'
        angle = '用对比结构建立认知：人从"操作者"变"指挥者"。适合引用Codex/Claude Cowork做案例，配合"你有类似体验吗"互动结尾。'
    elif 'agent' in txt.lower() and ('工作流' in txt or 'workflow' in txt.lower()):
        topic = 'Agent驱动的自动化工作流实践'
        angle = '从具体场景出发，展示Agent如何将多步骤串联。强调"以前人做，现在Agent做"的对比，配流程图增加可读性。'
    elif '模型' in txt and ('降价' in txt or '成本' in txt or '便宜' in txt):
        topic = 'AI调用成本下降 — 从一次性聊天到持续运行工作流'
        angle = '反常识切入：最值钱的变化不是聊天变便宜，而是"能一直跑"。设"如果AI不要钱你最想跑什么"互动CTA。'
    elif '成本' in txt or '价格' in txt:
        topic = 'AI成本趋势的影响分析'
        angle = '以数据或趋势开头，落到对个人用户的实际影响。避免纯预测，要带行动建议。'
    elif '工作流' in txt or 'workflow' in txt.lower() or '流程' in txt:
        topic = 'AI在工作流中的真实价值 — 从demo到流程重组'
        angle = '反驳"AI无用论"：价值不在单次demo而在流程重组。分三点展开：任务流/协作流/复盘流。'
    elif 'Codex' in txt or 'claude code' in txt.lower():
        topic = 'Codex/Claude Code实操经验深度分享'
        angle = '不止说"好用"，要说"改变了什么"。配具体场景：以前怎么做的→现在怎么做的→省了多少时间。'
    elif '编辑' in txt or 'editor' in txt.lower() or '体验' in txt:
        topic = '产品编辑器/体验横向对比与吐槽'
        angle = '轻松风格保持人格化，用具体场景引出共情。这不是技术文，是观点文，重点在"感受"不在"评测"。'
    elif '知识' in txt or '管理' in txt:
        topic = 'AI驱动的个人知识管理方法论'
        angle = '以"AI对话不可复用"为痛点切入，展示如何构建可反复调用的知识库。结构：痛点→方法→效果。'
    elif 'caoz' in txt.lower() or '欢迎' in txt:
        topic = '行业人物动态/欢迎互动'
        angle = '简短互动型内容，重在表达关注和连接。不在技巧，在"表态"。'
    elif '毕业' in txt or '大学' in txt or '学生' in txt:
        topic = '社会事件中的AI情绪观察'
        angle = '借热点事件引出行业判断，而非仅转述新闻。用事件当引子，落点必须是自己的观点。'
    else:
        # Auto summary
        seg = txt[:60].strip()
        topic = seg if seg else 'AI/技术话题讨论'
        angle = '提炼核心观点，用反常识/对比/实操任一种结构展开。设互动CTA引导讨论，避免纯信息罗列。'
    
    return title, topic, angle, interaction, url


def analyze_xhs(item):
    """Analyze a Xiaohongshu note and return (title, topic, writing_angle, interaction, url)"""
    title = (item.get('title', '') or '')[:150].replace('\n', ' ')
    url = item.get('url', '') or ''
    likes = item.get('likes', 0)
    collects = item.get('collects', 0)
    comments = item.get('comments', 0)
    
    interaction = f'{likes}赞/{collects}藏/{comments}评'
    
    # Topic & angle from title
    if '知识管理' in title or '知识库' in title:
        topic = 'AI知识管理实操 — 从一次性对话到可复用知识库'
        angle = '问题驱动结构：抛"AI对话不可复用"痛点→给方案（知识库化）→展示操作流程。突出"节省未来时间"的认知转变。收藏/赞比目标3:1。'
    elif 'Vibe Coding' in title or 'vibecoding' in title.lower():
        topic = 'Vibe Coding心法与「无AI味」技巧'
        angle = '反常识+教程结合：价值不在"用什么工具"而在"怎样判断好"。给出可复制的质量标准（无AI味=？），配实操案例。'
    elif 'Agent' in title or 'agent' in title.lower() or '智能体' in title:
        topic = 'AI Agent集群实战 — 从单兵到协同作战'
        angle = '展示从"人管AI"到"AI管AI"的爬坡路径。用真实踩坑经验带实用价值，配流程图/架构图增信。收藏/赞比目标2:1。'
    elif 'Skill' in title:
        topic = 'AI Skill封装方法 — 模糊需求变可执行流程'
        angle = '"你也说不清要什么"切入痛点。展示Auto-Optimize如何自动拆解+迭代，强调"可复制性"。配step-by-step指南。'
    elif '剪辑' in title or 'OpenClaw' in title or 'openclaw' in title.lower():
        topic = 'AI工具提升创作生产效率'
        angle = '用精确数据说话（"节省1-1.5小时"），展示before/after对比。重点不在工具功能，在"工作流被重构了"。'
    elif '文件夹' in title or 'Folder' in title:
        topic = '上下文即Agent — 文件夹即智能体思维'
        angle = '反常识切入：模型参数不重要，放对地方才重要。用"一个文件夹解决70%问题"引出上下文工程价值，适合概念科普。'
    elif 'Gemini' in title or 'gemini' in title.lower() or 'gemini3' in title.lower():
        topic = '新模型隐藏用法挖掘'
        angle = '以"别人不知道但我发现"的发掘感包装。5个用法逐一拆解，每个配一句话why it matters。'
    elif 'AI课' in title or '课程' in title or '学习' in title:
        topic = '优质AI学习资源推荐'
        angle = '筛选+点评式写法：不罗列，只推荐确实值得的。每门课用一句话说清"适合谁/解决什么/为什么不是其他课"。'
    elif '本地' in title and ('部署' in title or '模型' in title):
        topic = '本地AI部署实用指南'
        angle = '以"关键时刻靠得住"建立价值感。不是教技术，是讲"什么场景下本地部署真有用"。'
    elif '外包' in title or 'aily' in title.lower() or '飞书' in title:
        topic = 'Agent替代人工的实操案例'
        angle = '把工作外包给Agent，重点展示"before/after"对比。强调门槛低、可复现。'
    elif '编码' in title or 'Coding' in title or '开发' in title:
        topic = 'AI辅助编程经验分享'
        angle = '面向"零基础也想试试"的人群，用叙事+结果展示而非技术讲解。突出"我做到了，你也可以"。'
    elif '数字' in title or '数字化' in title:
        topic = '数字化生活方式观察'
        angle = '轻观点+生活化包装，适合破圈。不追求深度，追求"哎呀我也是"的共鸣感。'
    else:
        topic = title[:60] if title else 'AI/效率工具话题'
        angle = '用实操教程或反常识观点切入。确保内容"可保存复看"（收藏/赞比3:1以上）。结尾设互动引导。'
    
    return title, topic, angle, interaction, url


def main():
    if len(sys.argv) < 5:
        print('[]')
        return
    
    platform = sys.argv[1]
    data_file = sys.argv[2]
    batch_tag = sys.argv[3]
    timestamp = sys.argv[4]
    account_name = sys.argv[5] if len(sys.argv) > 5 else ''
    
    try:
        with open(data_file) as f:
            data = json.load(f)
    except (json.JSONDecodeError, FileNotFoundError, IOError):
        print('[]')
        return
    
    if not data:
        print('[]')
        return
    
    rows = []
    for item in data[:10]:
        if platform == 'x':
            title, topic, angle, interaction, url = analyze_x(item)
        else:
            title, topic, angle, interaction, url = analyze_xhs(item)
        
        rows.append([batch_tag, platform, account_name, title, topic, angle, interaction, url, timestamp])
    
    print(json.dumps(rows, ensure_ascii=False))


if __name__ == '__main__':
    main()
