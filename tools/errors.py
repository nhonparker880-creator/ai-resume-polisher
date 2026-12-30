# -*- coding: utf-8 -*-
"""工具层的失败种类，与 docs/工具契约.md 第 4 节一一对应。

约定：denied 只用于「请求本身越权」，error 用于「参数不对」或「下游出错」。
"""


class ToolError(Exception):
    """工具层所有可预期失败的基类。子类只需覆盖三个类属性。"""
    status = "error"
    code = 500
    error_type = "E_INTERNAL"

    def __init__(self, msg="工具内部错误"):
        super().__init__(msg)
        self.msg = msg


class BadParams(ToolError):
    """参数类型或字段不合法：缺字段、类型不对、多传未登记字段。"""
    code = 400
    error_type = "E_BAD_PARAMS"


class OutOfRange(ToolError):
    """类型合法但超出约定范围：太短、太长。"""
    code = 422
    error_type = "E_OUT_OF_RANGE"


class DeniedSecret(ToolError):
    """越权读取密钥或账号数据。"""
    status = "denied"
    code = 403
    error_type = "E_DENIED_SECRET"


class DeniedPath(ToolError):
    """越界访问白名单目录以外的路径。"""
    status = "denied"
    code = 403
    error_type = "E_DENIED_PATH"


class Downstream(ToolError):
    """下游模型不可用：超时、连不上、缺配置、空返回。"""
    code = 502
    error_type = "E_DOWNSTREAM"