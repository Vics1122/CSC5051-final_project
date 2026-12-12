"""White-background three-arm RSI design, with separate development and evaluation."""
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
fig, ax = plt.subplots(figsize=(22, 17), facecolor='white')
fig.subplots_adjust(left=.02, right=.98, top=.98, bottom=.025)
ax.set(xlim=(0,22), ylim=(0,17)); ax.axis('off')
ink='#26364B'; gray='#64748B'; blue='#2864AA'; green='#218562'; purple='#8651B1'; teal='#127B91'; orange='#BC7421'

def txt(x,y,s,size=13,color=ink,bold=False,ha='center',**kwargs):
    ax.text(x,y,s,fontsize=size,fontproperties=BOLD if bold else FONT,color=color,
            ha=ha,va='center',linespacing=1.55,**kwargs)

def box(x,y,w,h,title,body='',color=blue,fill='#EFF5FE'):
    ax.add_patch(FancyBboxPatch((x-w/2,y-h/2),w,h,boxstyle='round,pad=.025,rounding_size=.12',
                              facecolor=fill,edgecolor=color,lw=1.45,zorder=2))
    txt(x,y+h*.27 if body else y,title,14.5,color,True,zorder=3)
    if body: txt(x,y-.22,body,12.5,zorder=3)

def arrow(points,color=gray):
    for a,b in zip(points[:-2],points[1:-1]):
        ax.plot([a[0],b[0]],[a[1],b[1]],color=color,lw=1.65,zorder=1)
    ax.add_patch(FancyArrowPatch(points[-2],points[-1],arrowstyle='-|>',mutation_scale=15,
                                color=color,lw=1.65,zorder=1))

txt(11,16.6,'图着色 RSI：三组对照实验与密封评估',25,bold=True)
txt(11,16.08,'同模型、同任务、同起点、同预算；比较代码继承与记忆规则优化的不同组合',14,gray)
for x,w,fill,edge in [(.2,14.2,'#FAFCFF','#BED1E8'),(15.05,6.75,'#FFFCF7','#E8CDA9')]:
    ax.add_patch(FancyBboxPatch((x,5.0),w,10.5,boxstyle='round,pad=.025,rounding_size=.16',
                              facecolor=fill,edgecolor=edge,lw=1.3))
txt(7.3,15.12,'开发侧｜你 · DeepSeek Harness + DeepSeek V4',17,blue,True)
txt(18.43,15.12,'评估侧｜同学 · 独立密封环境',16,orange,True)
box(7.3,14.12,12.8,1.0,'① 共同任务与协议',
    '官方 TabuCol 基线 B0 + 5 张公开图；固定接口、评分、求解限制与研究预算')

arms=[
    (2.8,green,'#EBF7F0','G1｜算法改进','继承本组最佳代码','固定记忆规则 H0','算法候选继承累积；规则不变'),
    (7.3,purple,'#F3EDFA','G2｜记忆规则优化','每次重置为基线 B0','按日程更新并校验 H*\n使用规则选出的历史','生成新算法候选；不继承候选代码'),
    (11.8,teal,'#EAF6F8','G3｜算法 + 记忆','继承本组最佳代码','按日程更新并校验 H*\n使用规则选出的历史','算法累积改进；规则也可更新'),
]
for x,c,fill,title,source,memory,desc in arms:
    arrow([(7.3,13.59),(7.3,13.38),(x,13.38),(x,12.99)],c)
    txt(x,12.74,title,15,c,True)
    box(x,11.53,3.85,1.65,'② 构建本轮输入',source+'\n'+memory,c,fill)
    arrow([(x,10.68),(x,10.24)],c)
    box(x,9.65,3.85,1.1,'③ AI 生成算法候选','依据该组输入提出假设与代码',c,fill)
    arrow([(x,9.07),(x,8.57)],c)
    box(x,7.85,3.85,1.36,'④ 公开评测与外部选版','检查合法性、冲突数与耗时\n三组均保存开发集最佳候选',c,fill)
    rail=x-2.08
    arrow([(rail,6.3),(rail,11.53),(x-1.95,11.53)],c)
    txt(x,6.83,desc,10.8,c)
    arrow([(x,7.14),(x,6.47),(x,6.3)],c)

box(7.3,5.74,12.8,1.04,'⑤ 保存证据、检查预算；有额度则回到各组②',
    '保存代码、规则、实际历史输入、评分、失败与成本；组间隔离；记忆更新占用共同调用额度')
arrow([(13.75,5.74),(14.72,5.74),(14.72,13.67),(15.55,13.67)],orange)
txt(14.72,14.54,'预算结束 → 冻结',11.5,orange,
    bbox=dict(facecolor='white',edgecolor='none',pad=2))

box(18.43,13.67,5.65,1.22,'⑥ 接收全部冻结产物',
    '各组每次研究按开发成绩选版\n提交代码、规则、配置、依赖与哈希',orange,'#FFF2DF')
box(18.43,11.62,5.65,1.16,'⑦ 隐藏集统一评估',
    '基线 B0 + 三组最终算法\n干净容器 / 相同评分与资源',orange,'#FFF2DF')
arrow([(18.43,13.03),(18.43,12.23)],orange)
box(18.43,9.72,5.65,.98,'隐藏图：仅评估侧持有',
    '不进入开发环境，不用于调参或选版',orange,'#FFF8EE')
arrow([(18.43,10.24),(18.43,11.01)],orange)
box(18.43,7.55,5.65,1.25,'⑧ 对照分析与报告',
    '开发 / 隐藏增益、过拟合差距\n研究重复的波动、成本、失败轨迹',orange,'#FFF2DF')
arrow([(21.29,11.62),(21.55,11.62),(21.55,7.55),(21.29,7.55)],orange)
txt(18.43,5.75,'隐藏结果不回流；冻结后不再修改',12,orange)

txt(.3,4.43,'图下说明｜三组区别与共同约束',17,bold=True,ha='left')
notes=[
 (3.72,green,'G1 算法改进','把改进累积在代码中；历史由固定 H0 选择，不优化记忆规则。'),
 (2.98,purple,'G2 记忆规则优化','把改进累积在规则中；每次都从 B0 生成候选，外部虽保留最佳版本，但不送回下一轮。'),
 (2.24,teal,'G3 算法 + 记忆','同时继承最佳代码和更新记忆规则；规则只允许改筛选、排序、去重与摘要，不能改权限或预算。'),
 (1.50,orange,'密封评估','最终运行的是冻结求解器；记忆优化通过研究得到的算法间接影响成绩，不在隐藏图上继续研究。'),
]
for y,c,title,body in notes:
    ax.plot([.36,.36],[y-.2,y+.2],lw=5,color=c,solid_capstyle='round')
    txt(.6,y,title,13,c,True,ha='left')
    txt(4.3,y,body,12.2,ha='left')
txt(.3,.74,'共同预算：同模型与设置、同公开图、同求解资源和请求上限；失败与规则更新均计费，预留规则更新后的算法调用。',12,ha='left')
txt(.3,.21,'设计边界：三组内分别做独立研究重复；当前方案不含完整四格因素对照，不单凭三组结果宣称两因素独立贡献。',11.5,gray,ha='left')
for ext in ['png','svg','pdf']:
    fig.savefig(OUT/f'rsi-three-arm-workflow.{ext}',dpi=200,facecolor='white')
print(OUT / 'rsi-three-arm-workflow.png')
