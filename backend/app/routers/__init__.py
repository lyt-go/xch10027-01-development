"""业务路由汇总：所有模块共用一套资源路由，由领域服务完成分派。"""
from app.routers import do_verify, resource, analysis, stats

# 专用工作流路由放在通用资源路由之前注册；
# 通用资源的详情路径使用 {entry_id:int} 转换器，不会吞掉其他前缀下的多段路径。
ROUTERS = [do_verify, resource, analysis, stats]
