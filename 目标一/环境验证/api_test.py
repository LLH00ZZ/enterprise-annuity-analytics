"""只发送一个短测试问题，禁止记录密钥、内部地址、用户名、响应原文。"""
import argparse
import json
import sys
import time
import requests
from check import build_request
from local_config import load_config, NAMES


def post(req):
    with requests.Session() as client:
        client.trust_env = False
        response = client.send(req, timeout=(8, 30), allow_redirects=False)
        return response.status_code, response.content


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--example", action="store_true", help="用虚构样本测试中文业务回答")
    parser.add_argument("--check-only", action="store_true", help="只核对本机配置")
    args = parser.parse_args()
    cfg = load_config()
    missing = [k for k in NAMES if not cfg.get(k)]
    if missing:
        print("待填写", ", ".join(missing))
        return 2
    prompt = "只回复英文大写 OK，不能附加其他文字。"
    expected = "OK"
    if args.example:
        prompt = ("以下为虚构测试。相同报告期、计划和组合口径下，甲收益率为3.75%，乙为2.50%。"
                  "谁更高？相差多少个百分点？只按格式回复：甲比乙高X.XX个百分点。")
        expected = "甲比乙高1.25个百分点"
    req = build_request(cfg, prompt)
    print("PASS 实际配置格式和目标地址校验")
    if args.check_only:
        return 0
    start = time.monotonic()
    status, raw = post(req)
    print("HTTP", status, "耗时", round(time.monotonic()-start, 2), "秒")
    if status != 200:
        print({401:"未通过认证", 403:"拒绝访问，需核对服务权限或网络",
               429:"请求受限，请核对额度或频率"}.get(status, "未取得正常模型响应"))
        return 3
    obj = json.loads(raw)
    answer = obj["choices"][0]["message"]["content"]
    if isinstance(answer, str) and answer.strip().rstrip("。") == expected:
        print("PASS 真实模型按要求回复", expected)
        return 0
    print("响应结构存在，内容与预期不完全一致")
    return 4


if __name__ == "__main__":
    try:
        sys.exit(main())
    except requests.exceptions.SSLError:
        sys.exit("TLS 验证或握手失败，未关闭证书校验")
    except requests.exceptions.Timeout:
        sys.exit("请求超时")
    except (requests.exceptions.ConnectionError, OSError):
        sys.exit("文件或网络不可用")
    except Exception:
        sys.exit("本地配置或响应结构不符合手册，请检查。未输出敏感信息。")
