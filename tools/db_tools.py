import os
from dotenv import load_dotenv
from api.monitor import monitor
from mysql.connector import connect, Error
from langchain_core.tools import tool

load_dotenv()


# 加载配置文件方便后续使用
def get_db_config():
    """Get database configuration from environment variables."""
    config = {
        "host": os.getenv("MYSQL_HOST", "localhost"),
        "port": int(os.getenv("MYSQL_PORT", "3306")),
        "user": os.getenv("MYSQL_USER"),
        "password": os.getenv("MYSQL_PASSWORD"),
        "database": os.getenv("MYSQL_DATABASE"),
        "charset": os.getenv("MYSQL_CHARSET", "utf8mb4"),
        "collation": os.getenv("MYSQL_COLLATION", "utf8mb4_unicode_ci"),
        "autocommit": True,
        "connection_timeout": int(os.getenv("MYSQL_TIMEOUT", "10")),
        "sql_mode": os.getenv("MYSQL_SQL_MODE", "TRADITIONAL"),
    }
    # 移除 None 值
    config = {k: v for k, v in config.items() if v is not None}

    # 校验核心配置是否存在，如果缺失返回None，避免抛出异常
    required_keys = ["user", "password", "database"]
    missing_keys = [k for k in required_keys if k not in config]
    if missing_keys:
        return None

    return config

@tool
def list_sql_tables()->str:
    """
    查询当前库中所有可用的表！
    作用：为了模型识别有哪些可用的表！方便进行后续的自定义sql查询
    :return: 有表： 可用的表有：表1,表2,表3....  没有表: 没有可用的表   出现异常：查询出现异常：异常信息
    """

    # 埋点,调用工具了告诉前端哪个工具被调用了！！
    monitor.report_tool(tool_name="数据库表名查询工具：list_sql_tables", args={})
    # 加载数据库信息配置
    config = get_db_config()
    if not config:
        return {"error": "数据库配置缺失，无法使用数据库功能，请忽略这个工具的结果，使用其他可用的信息来回答用户的问题"}

    # 1. 创建一个链接
    # 2. 创建cursor
    # 3. cursor执行sql语句
    # 4. cursor获取返回结果
    # 5. 释放连接和cursor资源
    # 确保要捕捉异常信息，返回异常提示，避免直接报错！
    try:
        # 确保资源使用完毕一定释放 with
        with connect(**config) as  conn:
            with conn.cursor() as cursor:
                sql = "show tables"
                cursor.execute(sql)
                # 捕捉执行结果 要所有的表名称
                # [(表1),(表2),(表3)]
                tables = cursor.fetchall()
                if not tables:
                    return "没有可用的表"
                # 可用的表有：表1,表2,表3....
                # [表1,表2,表3]
                table_names = [table[0] for table in tables]
                return f"可用的表有：{', '.join(table_names)}"
    except Error as e:
        return {"error": f"数据库工具执行失败：{str(e)}，请忽略这个工具的结果，使用其他可用的信息来回答用户的问题"}


@tool
def get_table_data(table_name)->str:
    """
    查询指定表名的数据！当前工具调用之前，必须先调用list_sql_tables完成表名的校验！
    此工具的作用：1.可以完成单表数据的查询 2. 可以为多表查询提供表结果信息（列名&数据格式）
    :param table_name: 表名
    :return: csv格式的数据（模拟表格数据格式）
             1.第一行是列信息，列之间使用,（英文的逗号）分割
             2.第二行开始是表数据，值之间也使用,(英文的逗号)分割
             3.行和行之间使用\n分割
             4.至多表数据查询100条
             例如：
                id,name,age\n -> 列头
                1,张三,18\n
                1,张三,18\n    -> 至多查询100条
                1,张三,18\n
                1,张三,18\n
    """
    # 埋点,调用工具了告诉前端哪个工具被调用了！！
    monitor.report_tool(tool_name="数据库表数据查询工具：get_table_data", args={"table_name":table_name})

    # 获取数据库参数
    config = get_db_config()
    if not config:
        return {"error": "数据库配置缺失，无法使用数据库功能，请忽略这个工具的结果，使用其他可用的信息来回答用户的问题"}
    if not config:
        return {"error": "数据库配置缺失，无法使用数据库功能，请忽略这个工具的结果，使用其他可用的信息来回答用户的问题"}
    # 1. 创建一个链接
    # 2. 创建cursor
    # 3. cursor执行sql语句
    # 4. cursor获取返回结果
    # 5. 释放连接和cursor资源
    # 确保要捕捉异常信息，返回异常提示，避免直接报错！
    try:
        # 1. 创建一个链接
        with connect(**config) as  conn:
            # 2. 创建cursor
            with conn.cursor() as cursor:
                # 3. cursor执行sql语句
                sql = f"select * from {table_name} limit 100"
                cursor.execute(sql)
                # 4. cursor获取返回结果
                # 4.1 获取列的信息
                # 返回的查询结果的列的信息
                # description => [(id,列长度...),(),()]
                # 如果查询没有结果 -》 description 也是None
                description = cursor.description
                if not description:
                    return f"数据表：{table_name}为空没有数据！"
                # 4.2 获取查询结果
                # description =>  [(id,列长度...),(date,....),()] => 元组 index = 0 列名
                # [列1,列2,列3...]
                columns = [ desc[0] for desc in description ] # [1,2,3,4]
                # 表数据
                # [(1,张三),(2,李四),(3,二狗子)]
                rows = cursor.fetchall()
                # (1,张三) -> ('1','张三') -> '1,张三'
                # ['1,张三','1,张三','1,张三','1,张三','1,张三']
                results = [ ",".join(map(str,row)) for row in rows]

                # columns -> csv -> header
                # id,name,age
                header_str = ",".join(columns)
                # '1,张三'\n
                data_str = "\n".join(results)
                return f"{header_str}\n{data_str}"
    except Error as e:
        return {"error": f"数据库工具执行失败：{str(e)}，请忽略这个工具的结果，使用其他可用的信息来回答用户的问题"}


def _sql_tokens(sql):
    """Yield significant SQL tokens with nesting depth, ignoring quoted text/comments."""
    index, depth = 0, 0
    while index < len(sql):
        char = sql[index]
        if char.isspace():
            index += 1
            continue
        if sql.startswith("/*", index):
            end = sql.find("*/", index + 2)
            index = len(sql) if end < 0 else end + 2
            continue
        if char == "#" or (
            sql.startswith("--", index)
            and (index + 2 == len(sql) or sql[index + 2].isspace())
        ):
            end = sql.find("\n", index)
            index = len(sql) if end < 0 else end + 1
            continue
        start = index
        if char in "'\"`":
            quote = char
            index += 1
            while index < len(sql):
                if sql[index] == "\\":
                    index += 2
                elif sql[index] == quote:
                    index += 1
                    if index < len(sql) and sql[index] == quote:
                        index += 1
                    else:
                        break
                else:
                    index += 1
            # Keep its span, but do not interpret a quoted literal/identifier as a keyword.
            yield ("", depth, start, index)
            continue
        if char == "(":
            yield (char, depth, start, index + 1)
            depth += 1
            index += 1
            continue
        if char == ")":
            depth = max(depth - 1, 0)
        if char.isalpha() or char == "_":
            index += 1
            while index < len(sql) and (sql[index].isalnum() or sql[index] in "_$"):
                index += 1
            yield (sql[start:index].upper(), depth, start, index)
        else:
            index += 1
            yield (char, depth, start, index)


def _with_default_limit(query, max_rows=200):
    """Limit a SELECT query expression only when it has no explicit outer LIMIT."""
    cleaned = query.strip()
    tokens = list(_sql_tokens(cleaned))
    terminators = []
    while tokens and tokens[-1][0] == ";" and tokens[-1][1] == 0:
        terminators.append(tokens.pop())
    if not tokens:
        return cleaned

    # Parentheses enclosing the entire expression do not make its LIMIT a subquery LIMIT.
    expression = tokens
    while expression[0][0] == "(" and expression[-1][0] == ")":
        level = expression[0][1]
        if any(token[0] == ")" and token[1] == level for token in expression[1:-1]):
            break
        expression = expression[1:-1]
        if not expression:
            return cleaned
    level = expression[0][1]
    first = expression[0][0]
    top_level = [token[0] for token in expression if token[1] == level]
    if first == "WITH":
        # CTE definitions are nested; the first top-level DML word is the main statement.
        statement = next((word for word in top_level if word in {
            "SELECT", "INSERT", "UPDATE", "DELETE", "REPLACE"
        }), None)
        is_select = statement == "SELECT"
    else:
        # A UNION may start with a parenthesized SELECT query expression.
        is_select = first == "SELECT" or (
            first == "(" and next((token[0] for token in expression if token[0] not in {"(", ")"}), None)
            in {"SELECT", "WITH"}
        )
    if not is_select or "LIMIT" in top_level:
        return cleaned

    # Remove only terminal semicolons, preserving comments and string contents.
    for _, _, start, end in terminators:
        cleaned = cleaned[:start] + cleaned[end:]
    # Appending at the query-expression level preserves ORDER BY and duplicate column
    # names; wrapping a JOIN in a derived table would reject duplicate names in MySQL.
    # The newline also prevents a trailing --/# comment from swallowing LIMIT.
    return f"{cleaned}\nLIMIT {max_rows}"


@tool
def execute_sql_query(query)->str:
    """
    执行自定义查询sql语句！切记：执行之前，需要通过执行 list_sql_tables明确表名！执行get_table_data
    明确表结构和数据格式！
    未显式设置外层LIMIT的SELECT会被工具自动补充 LIMIT 200，
    防止大表全量结果撑爆上下文；需要全量数据请自己在SQL里做聚合（GROUP BY）。
    :param query: 要执行的自定义sql语句
    :return: csv格式的数据（模拟表格数据格式）
             1.第一行是列信息，列之间使用,（英文的逗号）分割
             2.第二行开始是表数据，值之间也使用,(英文的逗号)分割
             3.行和行之间使用\n分割
             4.未指定外层LIMIT时至多返回200行；显式LIMIT保留原语义
             例如：
                id,name,age\n -> 列头
                1,张三,18\n
                1,张三,18\n    -> 至多200行
                1,张三,18\n
                1,张三,18\n
    """
    # 埋点,调用工具了告诉前端哪个工具被调用了！！
    monitor.report_tool(tool_name="数据库表数据查询工具：execute_sql_query", args={"query":query})

    query = _with_default_limit(query)

    # 获取数据库参数
    config = get_db_config()
    # 1. 创建一个链接
    # 2. 创建cursor
    # 3. cursor执行sql语句
    # 4. cursor获取返回结果
    # 5. 释放连接和cursor资源
    # 确保要捕捉异常信息，返回异常提示，避免直接报错！
    try:
        # 1. 创建一个链接
        with connect(**config) as  conn:
            # 2. 创建cursor
            with conn.cursor() as cursor:
                # 3. cursor执行sql语句
                cursor.execute(query)
                # 4. cursor获取返回结果
                # 4.1 获取列的信息
                # 返回的查询结果的列的信息
                # description => [(id,列长度...),(),()]
                # 如果查询没有结果 -》 description 也是None
                description = cursor.description
                if not description:
                    return f"执行自定义SQL语句查询没有结果，sql为：{query}！"
                # 4.2 获取查询结果
                # description =>  [(id,列长度...),(date,....),()] => 元组 index = 0 列名
                # [列1,列2,列3...]
                columns = [ desc[0] for desc in description ] # [1,2,3,4]
                # 表数据
                # [(1,张三),(2,李四),(3,二狗子)]
                rows = cursor.fetchall()
                # (1,张三) -> ('1','张三') -> '1,张三'
                # ['1,张三','1,张三','1,张三','1,张三','1,张三']
                results = [ ",".join(map(str,row)) for row in rows]

                # columns -> csv -> header
                # id,name,age
                header_str = ",".join(columns)
                # '1,张三'\n
                data_str = "\n".join(results)
                return f"{header_str}\n{data_str}"
    except Error as e:
        return {"error": f"数据库工具执行失败：{str(e)}，请忽略这个工具的结果，使用其他可用的信息来回答用户的问题"}



if __name__ == "__main__":
    print(execute_sql_query("SELECT * FROM orders WHERE category = '数码电子'"))
