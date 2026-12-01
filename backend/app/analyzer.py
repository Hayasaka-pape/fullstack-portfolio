"""CSV を標準ライブラリの csv モジュールで読み、列ごとの基本統計を求める。"""

import csv
import math
from pathlib import Path

Number = int | float


class AnalysisError(Exception):
    """CSV を集計できない理由。ジョブの error 列にそのまま保存する。"""


def _to_number(text: str) -> Number | None:
    # Python の int/float は "1_000" を数値として読むが、CSV の値としては
    # 意図しないため、アンダースコアを含む値は数値にしない。
    if "_" in text:
        return None
    try:
        return int(text)
    except ValueError:
        pass
    try:
        value = float(text)
    except ValueError:
        return None
    return value if math.isfinite(value) else None


def _column_stats(name: str, values: list[str]) -> dict:
    filled = [v for v in values if v != ""]
    numbers = [n for n in map(_to_number, filled) if n is not None]
    # 非空の値の過半数が数値として読めれば数値列とみなし、数値として読めた値だけで計算する
    numeric = len(numbers) * 2 > len(filled)
    total = sum(numbers) if numeric else None
    return {
        "name": name,
        "count": len(filled),
        "unique": len(set(filled)),
        "numeric": numeric,
        "sum": total,
        "mean": total / len(numbers) if numeric else None,
        "min": min(numbers) if numeric else None,
        "max": max(numbers) if numeric else None,
    }


def analyze_csv_file(path: Path) -> dict:
    try:
        with path.open(encoding="utf-8-sig", newline="") as f:
            reader = csv.reader(f, strict=True)
            header = next(reader, None)
            if header is None:
                raise AnalysisError("ヘッダー行がありません")
            header = [h.strip() for h in header]
            # 列名が重複すると結果が区別できず、フロントの key もぶつかる
            if len(set(header)) != len(header):
                raise AnalysisError("列名が重複しています")
            columns: list[list[str]] = [[] for _ in header]
            rows = 0
            for row in reader:
                if not row:
                    continue
                if len(row) != len(header):
                    raise AnalysisError(
                        f"{reader.line_num} 行目の列数が {len(row)} です（ヘッダーは {len(header)} 列）"
                    )
                for values, cell in zip(columns, row):
                    values.append(cell.strip())
                rows += 1
    except UnicodeDecodeError:
        raise AnalysisError("UTF-8 のテキストとして読み込めません")
    except csv.Error as e:
        raise AnalysisError(f"CSV として解析できません: {e}")
    except OSError as e:
        raise AnalysisError(f"アップロードファイルを開けません: {e}")

    if rows == 0:
        raise AnalysisError("データ行がありません")

    return {
        "rows": rows,
        "columns": [_column_stats(name, values) for name, values in zip(header, columns)],
    }
