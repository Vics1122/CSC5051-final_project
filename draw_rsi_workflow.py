"""Export a white-background Chinese RSI workflow for discussion and poster drafting."""
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.font_manager import FontProperties
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch

ROOT = Path(__file__).resolve().parent
OUT = ROOT / 'figures'
OUT.mkdir(exist_ok=True)
FONT = FontProperties(fname='C:/Windows/Fonts/msyh.ttc')
BOLD = FontProperties(fname='C:/Windows/Fonts/msyhbd.ttc')
plt.rcParams['svg.fonttype'] = 'path'
fig, ax = plt.subplots(figsize=(20, 17), facecolor='white')
fig.subplots_adjust(left=.025, right=.975, bottom=.025, top=.98)
ax.set(xlim=(0, 20), ylim=(0, 17))
ax.axis('off')
ink='#23334A'; blue='#2D68B7'; green='#238363'; purple='#8654B4'; orange='#C77B22'; gray='#667487'

def text(x,y,s,size=14,color=ink,bold=False,ha='center',va='center',**kw):
    ax.text(x,y,s,fontproperties=BOLD if bold else FONT,fontsize=size,color=color,
            ha=ha,va=va,linespacing=1.6,**kw)

def box(x,y,w,h,title,body='',color=blue,fill='#EDF4FF',title_size=15):
    ax.add_patch(FancyBboxPatch((x-w/2,y-h/2),w,h,boxstyle='round,pad=0.035,rounding_size=0.13',
                              edgecolor=color,facecolor=fill,linewidth=1.5,zorder=2))
    if body:
        text(x,y+.23,title,title_size,color,True,zorder=3)
        text(x,y-.25,body,12.5,zorder=3)
    else: text(x,y,title,title_size,color,True,zorder=3)

def arrow(points,color=gray,label=None,labelpos=None):
    for a,b in zip(points[:-2],points[1:-1]):
        ax.plot([a[0],b[0]],[a[1],b[1]],color=color,lw=1.7,zorder=1)
    ax.add_patch(FancyArrowPatch(points[-2],points[-1],arrowstyle='-|>',mutation_scale=16,
                                color=color,linewidth=1.7,zorder=1))
    if label: text(*labelpos,label,11.5,color, bbox=dict(facecolor='white',edgecolor='none',pad=2),zorder=4)

text(10,16.55,'图着色任务的 RSI：算法改进 + 记忆规则优化',24,bold=True)
text(10,16.05,'公开开发中循环研究；冻结后独立评估；隐藏成绩不反馈给研究过程',13.5,gray)

# The panels identify responsibilities, rather than claiming a security boundary supplied by this drawing.
ax.add_patch(FancyBboxPatch((.25,5.3),12.15,10.2,boxstyle='round,pad=0.03,rounding_size=.18',
                          facecolor='#FAFCFF',edgecolor='#BCD0E8',linewidth=1.3))
ax.add_patch(FancyBboxPatch((13.05,5.3),6.7,10.2,boxstyle='round,pad=0.03,rounding_size=.18',
                          facecolor='#FFFCF7',edgecolor='#E7CDA7',linewidth=1.3))
text(6.3,15.12,'开发侧｜你：DeepSeek Harness + DeepSeek V4',16,blue,True)
text(16.4,15.12,'评估侧｜同学：独立密封环境',16,orange,True)

box(6.5,14.05,9.65,1.15,'① 固定任务与研究协议',
    '官方 TabuCol / 5 张公开图 / 接口、评分与共同预算',blue)
box(6.5,12.35,7.6,1.1,'② 构建本轮研究输入',
    '当前最佳算法 + 当前记忆规则选出的历史',blue)
arrow([(6.5,13.45),(6.5,12.93)])

box(3.45,10.5,4.95,1.15,'③A 算法改进',
    '修改搜索策略、初始化、重启或实现效率',green,'#EAF6F0')
box(9.25,10.5,4.95,1.15,'③B 记忆规则优化',
    '修改历史筛选、排序、去重与摘要规则',purple,'#F3ECFA')
arrow([(5.25,11.77),(5.25,11.38),(3.45,11.38),(3.45,11.1)],green)
arrow([(7.75,11.77),(7.75,11.38),(9.25,11.38),(9.25,11.1)],purple)
text(6.35,11.32,'按预定日程选择分支',10.5,gray)

box(3.45,8.8,4.95,1.2,'④A 开发评测与选版',
    '公开图：合法性、冲突数、耗时\n达标保留；否则回滚',green,'#EAF6F0')
box(9.25,8.8,4.95,1.2,'④B 校验规则并实际应用',
    '白名单 / 窗口与字节上限\n合法则启用；下一轮记录输入变化',purple,'#F3ECFA')
arrow([(3.45,9.9),(3.45,9.43)],green)
arrow([(9.25,9.9),(9.25,9.43)],purple)

box(6.5,6.98,8.5,1.12,'⑤ 保存版本与证据，检查剩余预算',
    '算法 / 规则 / 实际输入 / 评分 / 失败 / token 与时间',blue)
arrow([(3.45,8.17),(3.45,7.83),(5.1,7.83),(5.1,7.56)],green)
arrow([(9.25,8.17),(9.25,7.83),(7.9,7.83),(7.9,7.56)],purple)
arrow([(2.2,6.98),(.75,6.98),(.75,12.35),(2.65,12.35)],blue,
      '有预算：继续研究',(.75,13.1))
text(6.5,5.83,'两条分支共享研究预算；规则合法不等于规则有效',12,gray)

box(16.4,13.72,5.65,1.25,'⑥ 接收冻结产物',
    '代码、记忆规则、配置、依赖、哈希\n开发成绩选版后停止修改',orange,'#FFF2DF')
arrow([(10.79,6.98),(12.7,6.98),(12.7,13.72),(13.54,13.72)],orange,
      '预算结束 → 冻结提交',(12.7,14.63))
box(16.4,11.58,5.65,1.2,'⑦ 密封重跑最终求解器',
    '干净容器 / 固定评分器与资源\n原始基线及全部冻结版本同条件运行',orange,'#FFF2DF')
arrow([(16.4,13.06),(16.4,12.21)],orange)
box(16.4,9.67,5.65,1.05,'隐藏图仅在评估侧提供',
    '研究阶段不可见；不用于修改或选版',orange,'#FFF8ED')
arrow([(16.4,10.22),(16.4,10.95)],orange)
box(16.4,7.42,5.65,1.25,'⑧ 汇总结果与研究结论',
    '开发 / 隐藏增益与差距\n成本、波动、失败轨迹',orange,'#FFF2DF')
arrow([(19.25,11.58),(19.55,11.58),(19.55,7.42),(19.25,7.42)],orange)
text(16.4,5.83,'隐藏结果只用于最终分析，不回流开发侧',12,orange)

text(.4,4.72,'图下说明｜各部分的含义与评估边界',17,bold=True,ha='left')
notes=[
 (blue,'①②⑤ 研究控制','固定模型与工具权限、评分器和预算；控制器组织输入、管理版本并记录全部尝试。'),
 (green,'③A④A 算法优化','改进最终求解器；开发侧以冲突数与合法性选版，候选不能修改评分或数据。'),
 (purple,'③B④B 规则记忆优化','改变下一轮“看到什么历史”；必须留下新规则实际生效的证据，并通过对照检验收益。'),
 (orange,'⑥⑦⑧ 独立评估','冻结后统一运行隐藏数据；图着色只执行最终求解器，记忆规则通过它产生的算法间接影响成绩。'),
]
for y,(color,title,body) in zip([4.1,3.25,2.4,1.55],notes):
    ax.plot([.45,.45],[y-.24,y+.24],lw=5,color=color,solid_capstyle='round')
    text(.68,y+.1,title,13,color,True,ha='left')
    text(4.8,y+.1,body,12.2,ha='left')
text(.45,.64,'建议对照：独立尝试 / 固定记忆的迭代 / 记忆规则自更新的迭代；同模型、同起点、同共同预算。',12.2,ha='left')
text(.45,.16,'范围说明：本图是正式研究设计；目前仅官方基线已在本地公开数据上复现，后续双向研究与密封评估待执行。',11.5,gray,ha='left')
for ext in ['png','svg','pdf']:
    fig.savefig(OUT/f'rsi-dual-optimization-workflow.{ext}',dpi=200,facecolor='white')
print(OUT / 'rsi-dual-optimization-workflow.png')
