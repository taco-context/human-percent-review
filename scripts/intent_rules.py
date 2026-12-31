"""Human% 2.1. Observable user actions, independent of the report and AI provider."""
from __future__ import annotations

import re
import unicodedata

# 原创线索、创作主导、亲自改写、独立判断。提出要求不等于动手改过。
PROFILES = {
    "自主改写": (90, 85, 95, 75),
    "自稿校对": (95, 95, 90, 85),
    "自稿审阅": (85, 80, 65, 70),
    "主动纠错": (55, 85, 20, 95),
    "补充条件": (35, 55, 5, 45),
    "提供底稿": (50, 55, 10, 45),
    "限定校对": (65, 90, 55, 70),
    "委托重写": (65, 45, 10, 35),
    "协助润色": (90, 80, 45, 65),
    "已有方案": (75, 85, 20, 60),
    "明确取舍": (50, 90, 10, 95),
    "提出反例": (60, 75, 10, 95),
    "具体方案": (65, 85, 10, 70),
    "指定方向": (35, 75, 5, 55),
    "共同构思": (45, 60, 15, 50),
    "委托检查": (20, 40, 5, 30),
    "委托修改": (15, 30, 5, 25),
    "委托生成": (10, 20, 5, 15),
    "全权委托": (5, 10, 5, 10),
}

CONTEXT = re.compile(
    r"<(system-reminder|ide_[\w-]+|in-app-browser-context|external_codex_apps_open_page|"
    r"codex_internal_context|recommended_plugins|environment_context|realtime_delegation|"
    r"heartbeat|skill|send_user_message_question_reply|subagent_notification|image|linked_content|editor_selection|"
    r"local-command-stdout|command-name|command-message)\b[^>]*>.*?</\1>", re.S)
REQUEST = re.compile(r"(?m)^#{1,3}\s+my request(?: for codex)?\s*:\s*")
FENCE = "\x60" * 3
BLOCK = re.compile(FENCE + r".*?(?:" + FENCE + r"|\Z)", re.S)


def normalize(raw):
    s = unicodedata.normalize("NFKC", raw).casefold().strip()
    # IDE clients prepend paths, open tabs and pasted files. Keep only the request.
    request = REQUEST.search(s)
    if request:
        s = s[request.end():]
    if s.startswith(("# agents.md instructions", "<permissions instructions>", "<instructions>",
                     "<turn_aborted>", "this session is being continued", "side conversation boundary")):
        return ""
    s = CONTEXT.sub(" ", s)
    s = re.sub(r"</?user_query>", "", s)
    s = BLOCK.sub(" ", s)
    s = re.sub(r"(?ms)^(?:参考资料|引用内容|下面是参考材料|以下是参考资料|reference material)\s*:.*?"
               r"(?=^[ \t]*(?:我的要求|任务|要求|请|帮我|指令|task|please )|\Z)", " ", s)
    s = re.sub(r'(?m)^[ \t]*(?:>|引用\s*:|(?:user|assistant|system):).*', " ", s)
    # Keep a placeholder for a quoted design choice but don't score instructions inside it.
    s = re.sub(r'“[^”\n]*”|「[^」\n]*」|"[^"\n]*"|\x60[^\x60\n]*\x60|https?://\S+', " □ ", s)
    s = re.sub(r"‘[^’\n]*’|(?<!\w)'[^'\n]+'(?!\w)", " □ ", s)
    if len(s) > 2400:
        s = s[:1200] + " " + s[-1200:]
    return " ".join(s.split()).strip("。!?., ")


# Each pattern looks for a relation (actor + action, choice + reason, etc.).
# Generic approvals, verbosity, citations and dissatisfaction alone have no weight.
AUTHOR = r"(?<!帮)(?<!给)(?<!替)(?<!让)(?<!问)(?<!为)(?<!告诉)(?<!教)(?<!向)我(?:们)?(?:自己|已经|已|刚刚?|又|亲手|独立|之前|先|手动|这边|昨晚|昨天|前天|刚才|按[^,。!?]{1,12}?(?=把)|在.{1,10}?里){0,3}"
EDIT = re.compile(
    AUTHOR + r"(?:把[^,。!?]{1,28}?)?(?:改成了|改为了|改过了?|改了|修改了|重写了|重构了|调整了|补充了|"
    r"重新写了|删了|删掉了|加了|改完了|调了|改好了|合并了|替换了|补了|重画了|重排了|修了|改的|改动了)|"
    r"\bi(?:'ve| have| already| just| personally)? (?:rewrote|rewritten|revised|changed|edited|refactored|replaced|updated|fixed|removed)\b")
OWN = re.compile(
    AUTHOR + r"(?:把[^,。!?]{1,24}?)?(?:写|画|做|设计|起草|拟|整理|实现|完成|编写|梳理|列|算|推导|归纳|提炼|得|搭|拍|剪|建|规划|构思|标注|绘制|打样|调研)"
    r"(?:完了|好了|的|了|过了|出来了|出(?!来吗)|完(?!再|后|以后|就)|好(?!再|后|以后|就))|我的(?:初稿|草稿|原稿|原文|手稿|代码|设计稿|原型)|"
    r"我(?:先|自己|已经)?(?:写|画|拟)(?:一[段句个条]|了|好)?[^,。!?]{0,8}: *□|\bmy (?:own |first )?(?:draft|code|essay|design)\b|\bi(?: have|'ve| already| personally)? "
    r"(?:wrote|written|authored|drafted|designed|implemented|built|prepared|created|sketched|made|mapped|outlined|tested)\b")
GENERATED = re.compile(r"(?:ai|机器人|chatgpt|claude|codex|你)(?:帮我|给我|之前|刚才|已经|刚刚?|自己|为我|\s){0,5}"
                       r"(?:写的|写了|生成的|生成了|完成的|做的)|ai[- ]generated|(?:you|ai) wrote")
HANDOFF = re.compile(r"全权交给|全权负责|你(?:可以)?(?:来|自己|全权|自行|自由|来帮我)(?:决定|做主|看着办|发挥|定吧|安排|设计就好)|"
                     r"都交给你|全交给你|随便你|你看着办|你来定|你来选|自由发挥|全包了|从零开始帮我|you decide|do (?:it all|everything) for me|up to you")
REWRITE = re.compile(r"(?<!不要)(?<!别)(?<!禁止)(?<!不用)(?<!无需)(?<!not )(?<!don't )(?<!never )"
                     r"(?:重写|重新写|代写|全部改写|推倒重来|rewrite)")
REVIEW = re.compile(r"只(?:需|要|做|负责|用)?(?:帮我|给我)?(?:检查|校对|审阅|找出|指出|排查|核对|查|挑|标出|标注|验证|纠正|纠错|改错|看.{0,8}有没)|"
                    r"(?:检查|指出|找出|查找).{0,12}(?:错别字|逻辑漏洞|语病|拼写|语法错误)|校对|不要(?:改动|修改|改写|重写)(?:原文|内容|代码)|"
                    r"proofread|review only|only (?:check|review|flag|fix|correct)|check (?:for )?(?:typos|spelling|grammar)")
POLISH = re.compile(r"润色|优化措辞|调整表达|改下文风|精简|polish|improve (?:the )?wording")
INSPECT = re.compile(r"检查|核实|核对|查一下|查一查|排查|审阅|审查|评估|验证|看看.{0,24}(?:有没|是否|问题|合理|哪里|怎么|可行|风险|坑)|"
                     r"帮我(?:看看|看下|看一下|确认|比较|对比|分析)|\b(?:check|review|verify|audit|debug|evaluate|compare)\b")
REDO = re.compile(r"重(?:做|来|画|新(?:做|来|生成|设计))|再(?:改|来一版|试一|高级一点|好看一点)|"
                  r"(?:^|然后去做|请|麻烦你|给我|帮我|你来|你再|你去|继续|再|去做)(?:改一下|改写|修改|优化|调整|完善|修复|改改|迭代|改进)|"
                  r"改一下|改一改|优化一下|修一下|再来一次|redo|try again|make it better|improve (?:it|this)")
CREATE = re.compile(
    r"(?:帮我|给我|替我|请你?|交给你|你来|让你|需要你|为我|直接|麻烦你|能不能|可以|你去|你先|你把|你能|你再|我需要|我想要|我要|能否|你就).{0,18}"
    r"(?:写|做|生成|实现|设计|制作|搭建|开发|创作|输出|起草|画|完成|构思|制定|规划|分析|提出|整理|总结|翻译|代劳|编写|创建|搞定|想一|想个|选一|选个|决定|推荐|提供|安排|策划|建议|想法)|"
    r"^(?:生成|写一|做一|画一|设计一|实现|起草|创建|总结|翻译|开发一|整理一|出一|给一|列一|想一|来一|根据.{1,32}(?:写|做|生成|设计|制作|输出))|"
    r"\b(?:write|create|build|generate|design|implement|summarize|translate|suggest|choose|come up with|draft (?:a|an|the))\b")

# Human decisions take precedence over an accompanying request to execute.
CHOICE = re.compile(r"我(?:选|决定|倾向|认为|觉得|希望|更喜欢|建议|坚持|打算|要用|不要|想用)|"
                    r"保留|采用|选用|去掉|移除|移出|删掉|放弃|不用|不选|(?<!要)不要|(?<!能)不能|必须|改成|换成|换为|而不是|得用|只用|"
                    r"\bi (?:prefer|chose|choose|decided|want|picked|would keep|think)|\b(?:keep|remove|replace|use|avoid)\b")
REASON = re.compile(r"因为|考虑到|理由是|为了|原因是|所以|这样才|否则|这样能|会导致|是为了|以免|出于|"
                    r"容易(?:让|被|误|漏|出)|影响到|会让|看不清|看不懂|不方便|不利于|成本太|不符合|导致|"
                    r"\b(?:because|since|so that|otherwise|in order to|to avoid|given that)\b")
OBJECTION = re.compile(r"不(?:太)?(?:合理|合适|准确|对劲|可行|成立|符合|好用|对吧|应该|妥当|正确|科学)|有(?:个|点)?问题|"
                        r"有漏洞|这就错|有偏差|漏掉|忽略|不一定|不能说明|算错|错在|矛盾|搞反|不代表|"
                        r"doesn.t (?:work|follow|mean)|that.s wrong|won.t work|fails? (?:if|when|for)")
EXAMPLE = re.compile(r"比如|例如|举个|假设|如果|就算|即使|哪怕|万一|反例|实际上|明明|根本|可能全|也可能|未必|"
                      r"但(?:是)?|而且|却|依然|仍然|反而|一旦|并不|for example|even if|what if|instead|yet |when |but ")
TARGET = re.compile(r"(?:保留|去掉|删掉|移除|移出|取消|改成|改为|换成|换为|放在|放到|放大|缩小|改用|替换成|改回|放弃|采用|沿用|"
                    r"不要用|必须用|只用|只保留|别动|加上|移到|换掉|去除|改到|不要改|优先用|(?<!帮)(?<!替)我选|(?<!帮)(?<!替)我决定|我倾向|我更喜欢)"
                    r"(?!(?:一点|一下|你|哪个|什么|哪种|吗|么|吗$))[^,。!?]{1,30}|"
                    r"[^,。!?\s]{2,20}(?:完全|都|先|一律|全部|直接)?(?:移出|移除|不动|去掉|保留|删掉|不改|不要动|放前面|放后面|不要了|不可以修改)|"
                    r"\b(?:keep|replace|remove|avoid|use|move|switch to|i (?:prefer|chose|choose|picked|decided)) .{2,50}")
LIMIT = re.compile(r"(?:必须|不允许|(?<!能)不能|不得|(?<!可以)不可以|避免|限制在|控制在|不超过|至少|最多|(?<!要)不要|不需要|别再|不许|只允许|只能|"
                   r"一定要|不想要|保持|要求是|限定|禁止|别用|不采用|无需|不希望|不要再|更希望|具体要求|"
                   r"\b(?:must|don.t|do not|no more than|at most|only use|without)\b)[^,。!?]{2,50}")
PLAN = re.compile(r"我的(?:想法|思路|方案|计划|设想|建议|逻辑|要求|设计|原则)(?:是|如下|为|:)|我(?:打算|建议|计划|设想|想的是|的意思是)|"
                  r"按(?:照)?我(?:的|这个|给的|定的)|我来.{1,32}你(?:来|负责|只)|"
                  r"\b(?:my (?:idea|plan|proposal) is|i propose|i suggest|i plan to|follow my)\b")
IDEA = re.compile(r"我的(?:想法|思路|方案|计划|设想)|我有(?:一个|个)?(?:想法|思路|方案)|我在想|我的建议是|我打算|"
                  r"我(?:希望(?!你|您|能帮)|想让(?!你|您)|想把|想将|需要的|觉得应该|想做一个|想做个|想设计一个)|是否可以把|要不我们|"
                  r"my (?:idea|plan|proposal)|i propose|i.m thinking")
SEQUENCE = re.compile(r"(?:先|第一步|首先)[^。!?]{2,60}(?:再|然后|第二步)[^。!?]{2,50}(?:最后|接着|第三步|再)|"
                      r"(?:第一|1[.、:])[^。!?]{2,90}(?:第二|2[.、:])[^。!?]{2,90}(?:第三|3[.、:])")
ASK_CHOICE = re.compile(r"该不该|要不要|选哪个|保留哪个|你觉得.{0,16}(?:好还是|怎么选|选哪|该用)|是否应该|你决定|你来选|"
                        r"\b(?:should i|which one|you pick|you choose)\b")

# Compact directions often omit both "I" and "because". Look for a specified
# transformation, process or comparison rather than prompt length or vocabulary.
METHOD = re.compile(
    r"(?:先|就|只|都|改|得|直接|这次)(?:按(?!钮)|用(?!户)|选|放|列|查|处理|展示|显示|做成|留下)(?!一下|一看|看看|什么|哪个)[^,。!?]{2,32}|"
    r"(?:^|[,;。 ])(?:按(?!钮)(?:照)?|用(?!户|法|词|途|过|什么|哪个|于)|改用|采取|别把|别加|只改|加一|新增|加个|统一|增加|只留|改到|取消|单独)[^,。!?]{2,36}|"
    r"把[^,。!?]{1,28}(?:移|挪|留|换|调|减|放|拆|改到|加到|合并|分成|分为|缩|放大|变成|分开|排在|作为|设为|当成)[^,。!?]{1,32}|"
    r"[^,。!?]{2,16}(?:(?<![使作应引通费采利运调需会可没不常怎])用|按(?!钮)|配(?!色|置|合|方|套|音|图)|放(?:在|到|上|下|前|后|第)|排在|移到|设为|换|分成|改成|拆成)(?!户|量|法|词|途|于|得|过|了|什么|哪个|一下|一些|一点|更|好|自然|合适|来|的|吗|不用|起来)[^,。!?]{2,28}|"
    r"(?:先别|别急着|别再|别把|只需|只要)(?:改|把|动|写|做|画|换|生成|实现|增加|考虑)[^,。!?]{1,26}|而不是|不要把|只做[^,。!?]{2,24}|限定为|控制在|(?:靠左|靠右|居中|左对齐|右对齐|置顶|置底|分栏|分组|换行|加粗)|"
    r"\b(?:put|include|exclude|place|split|align|limit|set|add|switch|leave|retain|preserve) (?:the |a |an )?[\w-]+ (?:to |on |at |from |as |into |in |and |for |out |by |under )?")
CONTRAST = re.compile(
    r"(?:(?<!是)不是|不该|不能把|别把|你说|并非|本来是)[^。!?]{2,70}(?:而是|其实|却|但|已经|才是|应该|实际上|就|改成)|"
    r"(?:如果|就算|即便|即使|哪怕|万一|一旦|明明)[^。!?]{2,72}(?:仍然|也会|还会|没有|不一定|反而|就会|还是|怎么办|怎么能|不就|也能|却)|"
    r"[^,。!?]{1,20}(?:也可能|不等于|未必能|不能代表|并不能|不能证明|不意味着|掩盖了|不代表|不足以)[^,。!?]{2,40}|"
    r"\b(?:even if|what if|but that|instead of|rather than|not necessarily)\b")
FINDING = re.compile(
    r"(?:我|我们)(?:刚|刚才|已经|自己|实际)?(?:发现|试过|验证过|测试了|查过|确认了|复现|分析了|测过|对比了)[^。!?]{3,}|"
    r"(?:看不清|认不出|分不清|找不到|不知道怎么|看不出来|看不懂|看不到|太挤|太抢|太靠|太远|不明显|"
    r"重复.{0,6}(?:计算|计入|统计|显示)|会误|挤在一起|挡住|被遮|不方便|对不上|没考虑到|没有考虑|不一致|混在一起)|"
    r"\bi (?:noticed|found|checked|tested|tried|measured|compared|verified|observed) .{3,}")
ROLE = re.compile(r"我(?:们)?(?:来|会|负责|自己|这边|想|按.{1,15})(?:核对|审|验收|决定|检查|补|改|选|定|把关|拍板|画|确认|写|提供|做)|"
                  r"\bi(?:'ll| will) (?:handle|decide|verify|review|choose|do|take care of)\b")
REQUEST_EDIT = re.compile(
    r"重(?:排|算|写|画|发|做|建|来|试)(?:一下|一遍|吧|$)|(?:改|写|设计|修|做|调|排|说|弄|画)得(?:再|更)?[^。!?]{1,20}|"
    r"(?:再|帮忙|请|继续|重新|整体|稍微|先|你把|你再).{0,12}(?:改|完善|调整|处理|修复|优化|斟酌|考虑|分析|整理|打磨|精简|迭代|升级)|"
    r"(?:处理|修复|改善|完善|调整|优化|改进|想|整理|排|修|弄|美化|扩展|丰富|缩短|压缩|增加|减少|润色|再.{1,8})(?:一下|下吧|下$|一遍|点吧|一些|一点)|"
    r"(?:太|更|再).{0,10}(?:高级|专业|清晰|好看|精致|设计感|自然|美观|简洁|漂亮)(?:点|一点|一些|一些吧|些|吧)?$|"
    r"\b(?:improve|polish|rework|refine|fix|simplify|optimize|optimise|revise|reword|make it)\b")
REQUEST_CREATE = re.compile(
    r"(?:帮(?:忙|我|咱)?|给|麻烦|请|你来|你直接|你去|你先|你帮|你负责|交给你|替我|再来).{0,16}"
    r"(?:定个|写|做|想|解决|排|弄|找|搞|算|拟|画|出|给|跑|加|提供|设计|安排|翻译|研究|搜|整理|归纳|选|完成|提取|执行|列|解释|概括|提炼|重排|修复)|"
    r"(?:写|做|来|出|设计|整理|拟|列|编|提供|给|生成)(?:几|一|两|三|四|五|六|七|八|九|十|[0-9]+)?(?:份|篇|条|款|组|套|封|个|段|张|版|首|批|页)|"
    r"\b(?:prepare|invent|propose|recommend|decide|produce|make|find|give me|come up with)\b")
REQUEST_INSPECT = re.compile(r"(?:你|再|先|帮我|顺便|重新|^)(?:读一?下|看一?下|看看|看一看|分析下|帮我看看|查查|找找|觉得|怎么看|认为|有啥建议|了解下)|"
                             r"你.{0,5}(?:评一下|分析一下|确认一下|对比一下|诊断一下|推荐一下)|有什么建议|你怎么想")

# A correction or constraint can be the main contribution even when the
# speaker also asks the model to execute the work.
CORRECTION = re.compile(
    r"(?:我|刚才|刚刚|之前|前面|原先|上面|这里|那句|这句).{0,18}(?:搞错|弄错|算错|记错|写错|说错|说反|搞反|漏算|不对[,。])|"
    r"(?:更正|纠正|澄清)(?:一下|一点|个|:)|(?:不对|不是这样)[,。 ].{2,36}(?:应该|要用|应该用|得按|是指|得改)|"
    r"\b(?:i (?:was wrong|misspoke|got .{1,20} wrong)|correction:|no, .{2,60} (?:is|was|should|must) )")
SPEC = re.compile(
    r"(?:减半|加倍|翻倍|缩减|调高|调低|挪到|移至|并入|拆为|放置在|对齐到|固定在|限制为|缩到|加到|删到|最多只|"
    r"开在|排到|间隔为|改为|设成|限定在|分为|缩短到|由.{1,20}改为|从.{1,20}改到)|"
    r"(?:别|要|请|必须|正文|第二|第一|结尾|开头|标题).{0,12}(?:加上|体现|突出|弱化|围绕|强调|聚焦|单列|单独|展示|优先)|"
    r"(?:让|给)(?:用户|读者|客户|观众|参与者|大家|孩子|学生|家长|老人).{0,10}(?:先|能|不用|更容易|一眼|看懂|看到)|"
    r"\b(?:specifically|except for|limited to|exactly|no more than|no longer than|prioritize|focus on|based on my)\b")
CONDITION = re.compile(
    r"(?:有|只有|还剩|只剩|剩下|需要|最多|至少|总共|仅有|限时|限定|不超过|不能超过|低于|高于|少于|多于|超过|控制在|预算是?)"
    r"[\d一二三四五六七八九十两百千万半.]+(?:个|位|人|元|块|天|次|周|月|年|分钟|秒|小时|米|笔|页|字|行|段|%|px|cm)|"
    r"(?:其中|有人|他|她|它|孩子|客户|同事|老人|用户|家长|学生|人里|家里).{0,16}(?:不能|不吃|不喝|不爱|不喜欢|不懂|不想|不愿|过敏)|"
    r"(?:周|星期)[一二三四五六日天].{0,5}(?:有空|不行|没空|有课|没时间|休息|上班)|"
    r"\b(?:only have|budget of|limited to|maximum of|at least|at most) \d+")
OBSERVATION = re.compile(
    r"(?:之前|原先|这次|上次|实际|昨天|试了|测了).{0,28}(?:结果|发现|反馈|还是|出现|报错|失败|不行|没有)|"
    r"(?:换了|改了|加了|删了|一换|一改|一加|一删).{1,18}(?:就变|就不|就会|才会|才不)|"
    r"(?:访谈|实测|调研|测试|数据|反馈)(?:里|中|显示|发现|表明|结果是).{2,28}")

# User-originated thesis, sequence or literal replacement. A general "I want
# you to write ..." is a hand-off, not a proposed solution.
PROPOSAL = re.compile(
    r"我(?:们)?(?:的)?(?:准备|打算|想|拟|计划|希望|决定|想要)(?:从|把|借|用|拿|让|先|以|通过|将|主张|做成|改成|围绕|强调|突出|保留|设计成|设定|按照|试着)[^,。!?]{2,}|"
    r"(?:我(?:们)?(?:的)?(?:观点|看法|结论|判断|理解|主张|论点|论据|假说|核心|立意|设定|构想)|"
    r"我(?:已经)?想好了|我(?:看|读|听|观察|研究|比较|分析).{1,24}(?:发现|觉得|认为|注意到|在意|看出)|"
    r"(?:照|按)我(?:的|这|那).{1,16}(?:方案|想法|规则|逻辑|草图|提纲|结构|设计|框架|思路))|"
    r"(?:把|将|从|换|用|想|要).{0,30}?(?:改为|替换为|改成|换成|替换成|变成)\s*□|"
    r"(?:我想|我打算|开头|第一|先|想从|起初)[^。!?]{1,64}?(?:然后|接着|最后|接下来|第二|再把|同时|收尾|结束时)[^。!?]{2,32}|"
    r"(?:想从|以|用|从)\s*□\s*(?:写起|开始|开篇|开场|结尾|收尾|切入|引入|作为)|"
    r"(?:我|我们)(?:自己)?(?:想|琢磨|构思|研究|整理|设计|拟|定)(?:出|好|到)?了(?:一?个|一?套).{0,15}(?:办法|方法|方案|流程|主意|框架|步骤|思路|规则|设计)|"
    r"(?:每次|完成|成功|失败|确认|提交|结束|打开|启动|关闭|退出|保存|返回|超时)(?:时|以后|后|前|之前)[^,。!?]{0,12}(?:先|再|要|才)[^。!?]{2,50}(?:再|然后|才|否则|就)[^。!?]{1,20}|"
    r"\b(?:my (?:takeaway|view|point|conclusion|argument|reasoning|hypothesis|theory|approach|position|concept) (?:is|was)|"
    r"i (?:want|need) (?:the |our )?(?:reader|user|audience|viewer)s? to|i (?:believe|argue|suggest|propose|decided to)|"
    r"open with|lead with|start with .{1,40} then)\b")
DELEGATE_CHOICE = re.compile(
    r"(?:帮我|由你|你来|替我|你自己|你去|你再|请你|你)(?:想个|想一|选个|决定|挑个|挑一|确定|想想|拿主意|定个|构思|拟个)|"
    r"(?:你觉得|帮我选|帮我想|请你选|给我选).{0,16}(?:哪|怎么|什么|合适|更好)|"
    r"\b(?:you (?:choose|pick|decide)|choose (?:a|an|the)|decide (?:how|which|what|whether))\b")

DECIDED = re.compile(
    AUTHOR + r"(?:选好|选定|确定了|选了|挑了|挑好|定好|定了|决定了|决定用|敲定|想好了要|排除了|否决了)|"
    r"我(?:把|将)[^,。!?]{1,30}(?:定为|选为|排在|列为|作为|作为首选)|"
    r"\bi (?:have |already )?(?:picked|selected|chose|chosen|settled on|decided on)\b")
THESIS = re.compile(
    r"我(?:的)?[^,。!?]{0,12}(?:观点|论点|主张|论据|核心思想|结论|发现|看法|立场|判断|想法|思路|设计|假说|方案)(?:是|为|如下|:)|"
    r"\b(?:my|the) [\w -]{1,30} (?:says|reads|currently says) □|\bchange [\w -]{1,35} to [\w -]{1,35} only\b")


def classify(text):
    """Return one primary action per turn. Unclear or conversational turns abstain."""
    if not text or re.fullmatch(r"(?:请|先|暂时|你)?(?:不要|别|不用)(?:再)?(?:改|做|写|继续|动)(?:了|啦|吧)?", text):
        return None
    # Future or hypothetical actions and disclaimed ownership are not completed work.
    text = re.sub(r"(?:不是|并非|并不是|不算|不属于)我(?:自己)?(?:写|做|画|改|设计)?的|"
                  r"(?:(?:not|isn.t) my|i (?:didn.t|did not) (?:write|make|create))", "他人", text)
    # Make the implied subject of "帮我决定" explicit before identifying my choices.
    text = re.sub(r"(?:我(?:希望|想让)你|我希望您)(?:能)?", "请你", text)
    text = re.sub(r"(?:帮我|替我|给我)(?=决定|选定|选出|选个|选择|选一|想个|构思|判断|挑选)", "请你", text)
    if re.fullmatch(r"(?:how (?:can|do) i|i don.t know how to) use .+", text):
        return None
    # Don't treat a question about a possible edit as a completed edit.
    text = re.sub(r"(?:如果|假如|假设|要是|比如)我(?:们)?(?:自己|已经)?(?:把)?[^,。!?]{0,24}?"
                  r"(?:改|写|做|画|设计)|\b(?:what )?if i (?:wrote|rewrote|edited|made|changed)\b", "假设", text)
    text = re.sub(r"(?:不要|不用|不许|不能|别|无需|不让)(?:你)?(?:来|自己)?(?:自由发挥|决定|做主|全权负责)|"
                  r"\b(?:do not|don.t) (?:decide|choose) for me\b", "由我决定", text)
    edit = EDIT.search(text)
    own = OWN.search(text)
    if edit and not REWRITE.search(text[edit.end():]):
        return "自主改写"
    if HANDOFF.search(text) and not (edit or own):
        if SPEC.search(text) or CONDITION.search(text) or LIMIT.search(text):
            return "补充条件"
        return "全权委托"
    rewrite = REWRITE.search(text)
    if (edit or own) and rewrite:
        return "委托重写"
    review = REVIEW.search(text)
    if own:
        if review or re.search(r"核对.{1,18}(?:按|依据|对照)|check .{1,30}against", text):
            return "自稿校对"
        if POLISH.search(text) or REDO.search(text) or REQUEST_EDIT.search(text):
            return "协助润色"
        if INSPECT.search(text) or re.search(r"看看|反馈|评审|建议", text):
            return "自稿审阅"
        return "已有方案"

    if CORRECTION.search(text):
        return "主动纠错"
    decided = DECIDED.search(text)
    ask = ASK_CHOICE.search(text) or DELEGATE_CHOICE.search(text)
    choice = CHOICE.search(text) and not ask
    reason = REASON.search(text)
    if CONTRAST.search(text) or (OBJECTION.search(text) and (reason or EXAMPLE.search(text))):
        return "提出反例"
    if decided or ((choice or PROPOSAL.search(text)) and reason):
        return "明确取舍"
    if GENERATED.search(text):
        if rewrite or review or REDO.search(text) or POLISH.search(text):
            return "委托修改"
        if INSPECT.search(text) or REQUEST_INSPECT.search(text):
            return "委托检查"
    if review and not (rewrite or re.search(r"(?:再|然后|并|顺便)(?:帮我)?(?:生成|写一)", text)):
        return "限定校对"
    if PROPOSAL.search(text) or THESIS.search(text):
        return "具体方案"
    if re.search(r"(?:整理|优化|润色|修改|精简|改写|编辑|续写|补充|完善|polish|edit|revise)[^。!?]{0,35}□|"
                 r"□\s*[,。:]?\s*(?:请|帮我|你来)?(?:润色|改写|续写|精简|补充|完善)", text):
        return "提供底稿"
    finding = FINDING.search(text)
    if finding and re.search(r"我(?:试过|测过|发现|测试了|验证过|复现|对比了)|\bi (?:tested|tried|measured)|"
                             r"\b(?:update|change|replace|fix|correct|apply|convert)\b|请.{0,6}修复", text):
        return "明确取舍"
    if not ask:
        # Concrete requirements can coexist with delegated implementation.
        target = TARGET.search(text) or LIMIT.search(text) or METHOD.search(text)
        if (finding or OBSERVATION.search(text)) and target:
            return "明确取舍"
        if PLAN.search(text) or SEQUENCE.search(text):
            return "具体方案"
        if target or ROLE.search(text) or SPEC.search(text):
            return "指定方向"
        if IDEA.search(text):
            return "共同构思"
    if OBSERVATION.search(text) or (not ask and CONDITION.search(text)):
        return "补充条件"
    if rewrite or REDO.search(text) or POLISH.search(text) or REQUEST_EDIT.search(text) or re.search(r"帮我.{0,12}(?:细化|续完|续写|补全|扩写|补充)", text):
        return "委托修改"
    if CREATE.search(text) or ask or re.search(r"翻译一下|这句.{0,12}怎么说|(?:写|画|做|想)出来|写成|拟成|提炼|挑个|找个|补一下", text):
        return "委托生成"
    if INSPECT.search(text) or REQUEST_INSPECT.search(text):
        return "委托检查"
    if REQUEST_CREATE.search(text):
        return "委托生成"
    return None
