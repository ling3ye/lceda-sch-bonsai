"""Shared gates for template plan generation, write authorization and readback."""

from appearance import decoration
from check_net_names import check
from groups import require
from widths import legend


def names(owners, observed):
    issues = check(owners, observed, complete=True)
    require(not issues, "网络归属不符 " + "、".join(issues))


def ready(plan):
    require(plan.get("owners") and plan.get("design"), "缺设计或网络归属")
    names(plan["owners"], plan["design"])
    wp = plan.get("widthPlan")
    require(wp and plan.get("legend"), "禁止新绘：缺完整线宽计划和图例，" + str(plan["pending"]))
    if plan.get("schema") == 4:
        from composite_audit import preflight

        preflight(plan)
    else:
        require(
            plan.get("schema") == 3
            and plan.get("appearance") == decoration(plan["channels"], plan["flags"][-1][-1]),
            "缺功能框、标题或通道说明",
        )
    require(set(w["net"] for w in plan["wires"]) == set(plan["design"]["nets"]), "导线网络覆盖不全")
    require(plan["legend"] == legend(wp), "线宽图例与计划不符")
    require(
        [(w["net"], w["line"], w["width"]) for w in plan["wires"]]
        == [(s["net"], s["line"], s["level"]) for s in wp["segments"]],
        "线宽覆盖不全",
    )
