#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Module tiện ích kiểm tra nhanh Đại số & Hình học phẳng THCS bằng SymPy.
Có thể import trực tiếp hoặc chạy từ dòng lệnh để kiểm chứng biểu thức / phương trình.
"""

from __future__ import annotations

import argparse
import json
import sys
import sympy as sp


def verify_equivalence(expr1_str: str, expr2_str: str, positive_vars: bool = True) -> dict[str, object]:
    """Kiểm tra hai biểu thức đại số/căn thức có bằng nhau không (với biến dương)."""
    x, y, a, b = sp.symbols("x y a b", positive=positive_vars, real=True)
    local_ns = {"x": x, "y": y, "a": a, "b": b, "sqrt": sp.sqrt}
    e1 = sp.sympify(expr1_str, locals=local_ns)
    e2 = sp.sympify(expr2_str, locals=local_ns)
    diff = sp.simplify(sp.radsimp(sp.together(e1 - e2)))
    return {
        "expr1": str(e1),
        "expr2": str(e2),
        "simplified_expr1": str(sp.simplify(e1)),
        "difference": str(diff),
        "is_equal": diff == 0,
    }


def solve_equation(eq_lhs: str, eq_rhs: str = "0", var_name: str = "x") -> dict[str, object]:
    """Giải phương trình một ẩn trên tập số thực."""
    v = sp.Symbol(var_name, real=True)
    lhs = sp.sympify(eq_lhs, locals={var_name: v, "sqrt": sp.sqrt})
    rhs = sp.sympify(eq_rhs, locals={var_name: v, "sqrt": sp.sqrt})
    sols = sp.solve(sp.Eq(lhs, rhs), v)
    return {
        "equation": f"{lhs} = {rhs}",
        "solutions": [str(s) for s in sols],
        "latex_solutions": [sp.latex(s) for s in sols],
    }


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    parser = argparse.ArgumentParser(description="Kiểm chứng nhanh đại số THCS bằng SymPy.")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_eq = sub.add_parser("equiv", help="Kiểm tra biểu thức gốc và kết quả rút gọn")
    p_eq.add_argument("expr1")
    p_eq.add_argument("expr2")

    p_solve = sub.add_parser("solve", help="Giải phương trình 1 ẩn")
    p_solve.add_argument("lhs")
    p_solve.add_argument("rhs", nargs="?", default="0")

    args = parser.parse_args()
    if args.cmd == "equiv":
        res = verify_equivalence(args.expr1, args.expr2)
    else:
        res = solve_equation(args.lhs, args.rhs)
    print(json.dumps(res, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
