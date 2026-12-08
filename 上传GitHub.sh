#!/bin/bash
# 一键上传软件基线到 GitHub
# 用法： bash 上传GitHub.sh <仓库名> <GitHub个人访问Token>
# 示例： bash 上传GitHub.sh majiang-bot ghp_xxxxxxxxxxxxxxxxxxxx

set -e

REPO_NAME="$1"
TOKEN="$2"

if [ -z "$REPO_NAME" ] || [ -z "$TOKEN" ]; then
  echo "用法: bash 上传GitHub.sh <仓库名> <GitHub个人访问Token>"
  exit 1
fi

cd "$(dirname "$0")"

# 设置带 token 的远程地址
git remote set-url origin "https://${TOKEN}@github.com/huitaozhang94-sketch/${REPO_NAME}.git"

echo "=== 推送 master 分支 ==="
git push -u origin master

echo "=== 推送 202612-V1 标签 ==="
git push origin 202612-V1

echo "=== 完成 ==="
git remote set-url origin "https://github.com/huitaozhang94-sketch/${REPO_NAME}.git"
echo "仓库地址: https://github.com/huitaozhang94-sketch/${REPO_NAME}"
echo "基线标签: 202612-V1 (commit 677277f)"
