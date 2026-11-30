"""种子资源库（PRD §5.5：MVP 内置 ≥100 条精品资源，覆盖 5 大场景）。

来源：手工挑选公开 awesome list / 官方文档 / 豆瓣 / B站（视频统一用搜索页链接，
避免具体视频被下架后 404）。字段顺序：
(title, url, type, duration_min, difficulty, category, tags, quality_score)
type: video|doc|exercise|book|course；difficulty: beginner|intermediate|advanced
"""

SEED = [
    # ---------- skill · 前端 ----------
    ("React 官方文档 · 快速入门", "https://zh-hans.react.dev/learn", "doc", 120, "beginner", "skill", "React,前端,入门", 4.9),
    ("React 官方文档 · Hooks API 参考", "https://zh-hans.react.dev/reference/react/hooks", "doc", 90, "intermediate", "skill", "React,Hooks,前端", 4.9),
    ("useEffect 完全指南（overreacted）", "https://overreacted.io/zh-hans/a-complete-guide-to-useeffect/", "doc", 45, "intermediate", "skill", "React,Hooks,useEffect,前端", 4.8),
    ("MDN JavaScript 教程", "https://developer.mozilla.org/zh-CN/docs/Web/JavaScript", "doc", 300, "beginner", "skill", "JavaScript,前端,MDN", 4.9),
    ("现代 JavaScript 教程", "https://zh.javascript.info/", "doc", 600, "beginner", "skill", "JavaScript,前端,教程", 4.8),
    ("ECMAScript 6 入门（阮一峰）", "https://es6.ruanyifeng.com/", "book", 480, "intermediate", "skill", "JavaScript,ES6,前端", 4.7),
    ("TypeScript 官方手册", "https://www.typescriptlang.org/zh/docs/handbook/intro.html", "doc", 240, "intermediate", "skill", "TypeScript,前端", 4.8),
    ("Flexbox Froggy 青蛙游戏", "https://flexboxfroggy.com/#zh-cn", "exercise", 30, "beginner", "skill", "CSS,Flexbox,前端,练习", 4.6),
    ("CSS Grid Garden 种胡萝卜", "https://cssgridgarden.com/#zh-cn", "exercise", 30, "beginner", "skill", "CSS,Grid,前端,练习", 4.5),
    ("Next.js 官方互动课程", "https://nextjs.org/learn", "course", 300, "intermediate", "skill", "Next.js,React,前端", 4.7),
    ("B站搜索：React 18 实战教程", "https://search.bilibili.com/all?keyword=React%2018%20%E5%AE%9E%E6%88%98", "video", 600, "beginner", "skill", "React,前端,视频", 4.3),
    ("CodeSandbox 在线练习场", "https://codesandbox.io/", "exercise", 60, "beginner", "skill", "React,前端,练习,沙盒", 4.4),
    ("前端面试题汇总（GitHub）", "https://github.com/haizlin/fe-interview", "exercise", 300, "intermediate", "skill", "前端,面试,八股", 4.4),
    ("Vue 3 官方文档", "https://cn.vuejs.org/guide/introduction", "doc", 240, "beginner", "skill", "Vue,前端", 4.8),
    # ---------- skill · Python / 后端 ----------
    ("廖雪峰 Python 教程", "https://liaoxuefeng.com/books/python/introduction/index.html", "doc", 600, "beginner", "skill", "Python,入门,后端", 4.6),
    ("Python 官方教程（中文）", "https://docs.python.org/zh-cn/3/tutorial/", "doc", 480, "beginner", "skill", "Python,官方", 4.7),
    ("FastAPI 官方教程", "https://fastapi.tiangolo.com/zh/tutorial/", "doc", 240, "intermediate", "skill", "Python,FastAPI,后端,API", 4.8),
    ("SQLBolt 交互式 SQL 练习", "https://sqlbolt.com/", "exercise", 120, "beginner", "skill", "SQL,数据库,练习", 4.7),
    ("Real Python 教程站", "https://realpython.com/", "doc", 120, "intermediate", "skill", "Python,教程", 4.6),
    ("Go 语言之旅（A Tour of Go）", "https://go.dev/tour/", "exercise", 240, "beginner", "skill", "Go,后端,练习", 4.7),
    ("MIT The Missing Semester 中文", "https://missing-semester-cn.github.io/", "course", 480, "intermediate", "skill", "Linux,命令行,Git,工具", 4.8),
    ("Pro Git 中文版", "https://git-scm.com/book/zh/v2", "book", 360, "beginner", "skill", "Git,版本控制,工具", 4.8),
    ("Docker 从入门到实践", "https://yeasy.gitbook.io/docker_practice/", "book", 300, "intermediate", "skill", "Docker,运维,容器", 4.6),
    ("SQL 必知必会（图灵）", "https://book.douban.com/subject/35167240/", "book", 360, "beginner", "skill", "SQL,数据库,书", 4.5),
    # ---------- skill · AI / 机器学习 ----------
    ("The Illustrated Transformer 图解", "https://jalammar.github.io/illustrated-transformer/", "doc", 60, "intermediate", "skill", "Transformer,深度学习,NLP,注意力", 4.9),
    ("B站搜索：李宏毅机器学习", "https://search.bilibili.com/all?keyword=%E6%9D%8E%E5%AE%8F%E6%AF%85%20%E6%9C%BA%E5%99%A8%E5%AD%A6%E4%B9%A0", "video", 1200, "beginner", "skill", "机器学习,深度学习,视频", 4.8),
    ("Karpathy: Neural Networks Zero to Hero", "https://karpathy.ai/zero-to-hero.html", "course", 900, "intermediate", "skill", "深度学习,神经网络,GPT,Transformer", 4.9),
    ("Hugging Face NLP 课程（中文）", "https://huggingface.co/learn/nlp-course/zh-CN/chapter1/1", "course", 600, "intermediate", "skill", "NLP,Transformer,HuggingFace,大模型", 4.8),
    ("动手学深度学习 d2l.ai", "https://zh.d2l.ai/", "book", 1200, "intermediate", "skill", "深度学习,PyTorch,机器学习", 4.9),
    ("PyTorch 官方 60 分钟入门", "https://pytorch.org/tutorials/beginner/deep_learning_60min_blitz.html", "doc", 60, "beginner", "skill", "PyTorch,深度学习", 4.6),
    ("Attention Is All You Need 原论文", "https://arxiv.org/abs/1706.03762", "doc", 90, "advanced", "skill", "Transformer,论文,注意力,NLP", 4.8),
    ("Prompt Engineering Guide 中文", "https://www.promptingguide.ai/zh", "doc", 120, "beginner", "skill", "提示词,LLM,AI,大模型", 4.6),
    ("Anthropic Claude API 官方文档", "https://docs.anthropic.com/", "doc", 90, "intermediate", "skill", "Claude,LLM,API,Agent", 4.7),
    ("吴恩达机器学习（Coursera）", "https://www.coursera.org/specializations/machine-learning-introduction", "course", 1800, "beginner", "skill", "机器学习,吴恩达", 4.9),
    ("LangChain 官方文档", "https://python.langchain.com/docs/introduction/", "doc", 180, "intermediate", "skill", "LLM,Agent,RAG", 4.4),
    ("3Blue1Brown 线性代数本质（B站搜索）", "https://search.bilibili.com/all?keyword=3Blue1Brown%20%E7%BA%BF%E6%80%A7%E4%BB%A3%E6%95%B0", "video", 180, "beginner", "skill", "数学,线性代数,深度学习", 4.9),
    # ---------- skill · 算法 ----------
    ("LeetCode 热题 100", "https://leetcode.cn/studyplan/top-100-liked/", "exercise", 3000, "intermediate", "skill", "算法,LeetCode,刷题,面试", 4.9),
    ("代码随想录", "https://programmercarl.com/", "doc", 600, "beginner", "skill", "算法,数据结构,刷题,面试", 4.8),
    ("Hello 算法（图解）", "https://www.hello-algo.com/", "book", 480, "beginner", "skill", "算法,数据结构,图解", 4.8),
    ("labuladong 的算法笔记", "https://labuladong.online/algo/", "doc", 600, "intermediate", "skill", "算法,刷题,框架思维", 4.6),
    ("OI Wiki", "https://oi-wiki.org/", "doc", 300, "advanced", "skill", "算法,竞赛,数据结构", 4.7),
    ("牛客网在线编程题库", "https://www.nowcoder.com/exam/oj", "exercise", 600, "intermediate", "skill", "刷题,面试,笔试", 4.4),
    # ---------- skill · 产品 / 设计 ----------
    ("人人都是产品经理", "https://www.woshipm.com/", "doc", 60, "beginner", "skill", "产品,产品经理", 4.2),
    ("Figma 官方帮助中心", "https://help.figma.com/hc/en-us", "doc", 120, "beginner", "skill", "设计,Figma,UI", 4.5),
    ("Laws of UX 用户体验法则", "https://lawsofux.com/", "doc", 60, "beginner", "skill", "设计,UX,心理学", 4.7),
    ("Refactoring UI", "https://www.refactoringui.com/", "book", 240, "intermediate", "skill", "设计,UI,前端", 4.7),
    ("《俞军产品方法论》", "https://book.douban.com/subject/34907971/", "book", 480, "intermediate", "skill", "产品,方法论,书", 4.5),
    ("Material Design 3 规范", "https://m3.material.io/", "doc", 120, "intermediate", "skill", "设计,规范,UI", 4.6),
    # ---------- exam · 备考 ----------
    ("研招网（中国研究生招生信息网）", "https://yz.chsi.com.cn/", "doc", 30, "beginner", "exam", "考研,报名,官方", 4.8),
    ("B站搜索：张宇 基础30讲", "https://search.bilibili.com/all?keyword=%E5%BC%A0%E5%AE%87%20%E5%9F%BA%E7%A1%8030%E8%AE%B2", "video", 1800, "beginner", "exam", "考研,数学,高数", 4.6),
    ("B站搜索：徐涛 核心考案", "https://search.bilibili.com/all?keyword=%E5%BE%90%E6%B6%9B%20%E6%A0%B8%E5%BF%83%E8%80%83%E6%A1%88", "video", 1200, "beginner", "exam", "考研,政治", 4.6),
    ("B站搜索：王道 408", "https://search.bilibili.com/all?keyword=%E7%8E%8B%E9%81%93%20408", "video", 2400, "intermediate", "exam", "考研,408,计算机,操作系统,数据结构", 4.7),
    ("考研帮", "https://www.kaoyan.com/", "doc", 60, "beginner", "exam", "考研,资讯,真题", 4.2),
    ("墨墨背单词", "https://www.maimemo.com/", "exercise", 30, "beginner", "exam", "单词,英语,考研,记忆", 4.6),
    ("Anki 间隔重复记忆卡", "https://apps.ankiweb.net/", "exercise", 30, "beginner", "exam", "记忆,单词,卡片,复习", 4.7),
    ("扇贝单词网页版", "https://web.shanbay.com/web/main", "exercise", 30, "beginner", "exam", "单词,英语", 4.3),
    ("OSTEP 操作系统导论（免费书）", "https://pages.cs.wisc.edu/~remzi/OSTEP/", "book", 900, "advanced", "exam", "操作系统,408,计算机", 4.8),
    ("CS 自学指南 CSDIY", "https://csdiy.wiki/", "doc", 120, "beginner", "exam", "计算机,自学,转行,课程表", 4.8),
    ("雅思官方备考资源", "https://ielts.org/take-a-test/preparation", "doc", 120, "intermediate", "exam", "雅思,英语,出国", 4.5),
    ("托福官方备考（ETS）", "https://www.ets.org/toefl.html", "doc", 90, "intermediate", "exam", "托福,英语,出国", 4.5),
    ("PMP 认证官方页（PMI）", "https://www.pmi.org/certifications/project-management-pmp", "doc", 60, "intermediate", "exam", "考证,PMP,项目管理", 4.3),
    ("中国教育考试网（四六级等）", "https://www.neea.edu.cn/", "doc", 30, "beginner", "exam", "四六级,考证,官方", 4.4),
    ("B站搜索：考研英语 真题精讲", "https://search.bilibili.com/all?keyword=%E8%80%83%E7%A0%94%E8%8B%B1%E8%AF%AD%20%E7%9C%9F%E9%A2%98", "video", 900, "intermediate", "exam", "考研,英语,真题", 4.4),
    # ---------- fitness · 锻炼 ----------
    ("Keep 官网", "https://www.gotokeep.com/", "course", 30, "beginner", "fitness", "健身,训练,App", 4.4),
    ("B站搜索：帕梅拉 30分钟全身燃脂", "https://search.bilibili.com/all?keyword=%E5%B8%95%E6%A2%85%E6%8B%89%2030%E5%88%86%E9%92%9F", "video", 30, "beginner", "fitness", "健身,减脂,有氧,帕梅拉", 4.7),
    ("《囚徒健身》", "https://book.douban.com/subject/24532184/", "book", 480, "beginner", "fitness", "健身,力量,自重,书", 4.4),
    ("NHS Couch to 5K 跑步入门", "https://www.nhs.uk/live-well/exercise/running-and-aerobic-exercises/get-running-with-couch-to-5k/", "course", 540, "beginner", "fitness", "跑步,有氧,入门", 4.6),
    ("《硬派健身》", "https://book.douban.com/subject/26595855/", "book", 360, "beginner", "fitness", "健身,科普,减脂,增肌", 4.5),
    ("MuscleWiki 动作库", "https://musclewiki.com/", "doc", 30, "beginner", "fitness", "健身,动作,力量,图解", 4.7),
    ("B站搜索：Tabata 高强度间歇训练", "https://search.bilibili.com/all?keyword=tabata%20%E8%AE%AD%E7%BB%83", "video", 20, "intermediate", "fitness", "HIIT,有氧,减脂", 4.4),
    ("中国居民膳食指南", "http://dg.cnsoc.org/", "doc", 60, "beginner", "fitness", "饮食,营养,减脂", 4.5),
    ("Yoga With Adriene（YouTube）", "https://www.youtube.com/user/yogawithadriene", "video", 30, "beginner", "fitness", "瑜伽,拉伸,放松", 4.7),
    ("Strava 跑步骑行记录", "https://www.strava.com/", "exercise", 15, "beginner", "fitness", "跑步,记录,骑行", 4.5),
    ("《一平米健身》（斌卡）", "https://book.douban.com/subject/27031550/", "book", 300, "beginner", "fitness", "健身,居家,书", 4.2),
    ("StrongLifts 5x5 力量计划", "https://stronglifts.com/stronglifts-5x5/", "course", 180, "beginner", "fitness", "力量,健身,杠铃,计划", 4.6),
    ("B站搜索：跟练 核心训练 10分钟", "https://search.bilibili.com/all?keyword=%E6%A0%B8%E5%BF%83%E8%AE%AD%E7%BB%83%2010%E5%88%86%E9%92%9F", "video", 10, "beginner", "fitness", "核心,腹肌,跟练", 4.3),
    # ---------- reading · 读书 ----------
    ("豆瓣读书 Top 250", "https://book.douban.com/top250", "doc", 30, "beginner", "reading", "书单,读书,豆瓣", 4.6),
    ("《如何阅读一本书》", "https://book.douban.com/subject/1013208/", "book", 600, "beginner", "reading", "读书方法,阅读,经典", 4.6),
    ("微信读书网页版", "https://weread.qq.com/", "book", 60, "beginner", "reading", "读书,电子书,App", 4.6),
    ("《卡片笔记写作法》", "https://book.douban.com/subject/35503571/", "book", 420, "intermediate", "reading", "笔记,写作,读书方法,卡片", 4.3),
    ("flomo 浮墨笔记", "https://flomoapp.com/", "doc", 20, "beginner", "reading", "笔记,记录,卡片", 4.5),
    ("得到 App", "https://www.dedao.cn/", "course", 30, "beginner", "reading", "听书,读书,课程", 4.2),
    ("Project Gutenberg 免费英文原著", "https://www.gutenberg.org/", "book", 600, "intermediate", "reading", "英文原著,阅读,英语,免费", 4.6),
    ("《纳瓦尔宝典》", "https://book.douban.com/subject/35876272/", "book", 360, "beginner", "reading", "财富,幸福,人生,书", 4.4),
    ("《认知觉醒》", "https://book.douban.com/subject/35193035/", "book", 420, "beginner", "reading", "成长,自我管理,认知,书", 4.3),
    ("Readwise 划线回顾", "https://readwise.io/", "doc", 20, "intermediate", "reading", "笔记,复习,划线", 4.4),
    ("《非暴力沟通》", "https://book.douban.com/subject/3533221/", "book", 360, "beginner", "reading", "沟通,心理,书", 4.5),
    ("《思考，快与慢》", "https://book.douban.com/subject/10785583/", "book", 600, "intermediate", "reading", "心理学,决策,认知,书", 4.5),
    ("《被讨厌的勇气》", "https://book.douban.com/subject/26369699/", "book", 360, "beginner", "reading", "心理,哲学,阿德勒,书", 4.5),
    # ---------- general · 通用 ----------
    ("《番茄工作法图解》", "https://book.douban.com/subject/5916234/", "book", 180, "beginner", "general", "时间管理,效率,番茄钟", 4.3),
    ("Notion 学生模板库", "https://www.notion.com/templates/category/students", "doc", 30, "beginner", "general", "工具,模板,Notion,计划", 4.4),
    ("《刻意练习》", "https://book.douban.com/subject/26895993/", "book", 420, "beginner", "general", "学习方法,成长,练习", 4.4),
    ("Learning How to Learn（Coursera）", "https://www.coursera.org/learn/learning-how-to-learn", "course", 600, "beginner", "general", "学习方法,记忆,大脑", 4.9),
    ("费曼学习法（Farnam Street）", "https://fs.blog/feynman-technique/", "doc", 20, "beginner", "general", "学习方法,费曼", 4.6),
    ("间隔重复互动科普 ncase", "https://ncase.me/remember/", "doc", 30, "beginner", "general", "记忆,学习方法,遗忘曲线", 4.7),
    ("Forest 专注森林", "https://www.forestapp.cc/", "exercise", 10, "beginner", "general", "专注,效率,番茄钟", 4.4),
    ("《掌控习惯》（Atomic Habits）", "https://book.douban.com/subject/34996517/", "book", 360, "beginner", "general", "习惯,成长,书", 4.6),
    ("《搞定 GTD》", "https://book.douban.com/subject/4849382/", "book", 360, "intermediate", "general", "时间管理,GTD,效率", 4.3),
    ("滴答清单", "https://dida365.com/", "exercise", 15, "beginner", "general", "任务管理,工具,清单", 4.5),
    ("康奈尔笔记法指南（Cornell）", "https://lsc.cornell.edu/how-to-study/taking-notes/cornell-note-taking-system/", "doc", 20, "beginner", "general", "笔记,学习方法", 4.5),
    ("Headspace 冥想入门", "https://www.headspace.com/meditation/meditation-for-beginners", "course", 30, "beginner", "general", "冥想,专注,放松", 4.4),
    ("TEDx：20 小时学会任何东西", "https://www.youtube.com/watch?v=5MgBikgcWnY", "video", 20, "beginner", "general", "学习方法,TED", 4.5),
    ("中国大学 MOOC", "https://www.icourse163.org/", "course", 60, "beginner", "general", "网课,大学,通用", 4.5),
    ("B站知识区", "https://www.bilibili.com/v/knowledge", "video", 30, "beginner", "general", "网课,视频,科普", 4.4),
    ("Coursera", "https://www.coursera.org/", "course", 60, "beginner", "general", "网课,证书,英文", 4.6),
    ("多邻国 Duolingo", "https://www.duolingo.com/", "exercise", 15, "beginner", "general", "英语,语言,游戏化", 4.5),
    ("每日英语听力", "https://www.eudic.net/v4/en/app/ting", "exercise", 20, "beginner", "general", "英语,听力", 4.4),
    ("Grammarly 英语写作助手", "https://www.grammarly.com/", "exercise", 20, "intermediate", "general", "英语,写作,工具", 4.4),
    ("艾宾浩斯复习计划表（GitHub）", "https://github.com/Evich/ebbinghaus", "doc", 15, "beginner", "general", "记忆,复习,遗忘曲线", 4.0),
]


def seed_if_empty(conn):
    count = conn.execute("SELECT COUNT(*) AS c FROM resource").fetchone()["c"]
    if count:
        return count
    conn.executemany(
        """INSERT INTO resource (title, url, type, duration_min, difficulty, category,
                                 tags, quality_score) VALUES (?,?,?,?,?,?,?,?)""",
        SEED)
    return len(SEED)
