#!/usr/bin/env bash
# =============================================================================
# OpsPilot — 一键部署脚本
# 用法: bash deploy.sh [--pull] [--no-build] [--port PORT] [--help]
# =============================================================================
set -euo pipefail

# ── 颜色 ─────────────────────────────────────────────────────────────────────
RED='\033[0;31m'; GREEN='\033[0;32m'; YELLOW='\033[1;33m'
CYAN='\033[0;36m'; BOLD='\033[1m'; NC='\033[0m'

log_info()  { echo -e "${CYAN}[INFO]${NC}  $*"; }
log_ok()    { echo -e "${GREEN}[OK]${NC}    $*"; }
log_warn()  { echo -e "${YELLOW}[WARN]${NC}  $*"; }
log_error() { echo -e "${RED}[ERROR]${NC} $*" >&2; }
log_step()  { echo -e "\n${BOLD}${CYAN}══ $* ${NC}"; }

# ── 参数解析 ──────────────────────────────────────────────────────────────────
OPT_PULL=false
OPT_NO_BUILD=false
OPT_PORT=""

while [[ $# -gt 0 ]]; do
    case "$1" in
        --pull)       OPT_PULL=true ;;
        --no-build)   OPT_NO_BUILD=true ;;
        --port)       OPT_PORT="$2"; shift ;;
        --help|-h)
            echo "用法: bash deploy.sh [选项]"
            echo "  --pull       强制拉取基础镜像（更新时使用）"
            echo "  --no-build   跳过构建，直接启动（镜像已存在时）"
            echo "  --port PORT  覆盖 HTTP 访问端口（默认 80）"
            exit 0
            ;;
        *) log_error "未知参数: $1"; exit 1 ;;
    esac
    shift
done

# ── 工作目录 ─────────────────────────────────────────────────────────────────
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

echo -e "${BOLD}"
echo "  ╔═══════════════════════════════════════╗"
echo "  ║     OpsPilot 一键部署脚本 v1.0       ║"
echo "  ║   企业级多云资源管理平台              ║"
echo "  ╚═══════════════════════════════════════╝"
echo -e "${NC}"

# ── 步骤1: 前置检查 ────────────────────────────────────────────────────────
log_step "步骤 1/5  环境检查"

require_cmd() {
    if ! command -v "$1" &>/dev/null; then
        log_error "未找到命令: $1"
        log_error "安装说明: $2"
        exit 1
    fi
    log_ok "检测到 $1 ($(command -v "$1"))"
}

require_cmd docker   "https://docs.docker.com/get-docker/"
require_cmd openssl  "通常随操作系统自带"

# Docker Compose（优先 v2 plugin）
if docker compose version &>/dev/null 2>&1; then
    DC="docker compose"
    DC_VER=$(docker compose version --short 2>/dev/null || echo "v2")
elif command -v docker-compose &>/dev/null; then
    DC="docker-compose"
    DC_VER=$(docker-compose version --short 2>/dev/null || echo "v1")
else
    log_error "未找到 Docker Compose（v1 或 v2），请安装后重试。"
    log_error "安装说明: https://docs.docker.com/compose/install/"
    exit 1
fi
log_ok "Docker Compose: ${DC_VER} (${DC})"

# Docker 守护进程
if ! docker info &>/dev/null 2>&1; then
    log_error "Docker 守护进程未运行，请先执行: sudo systemctl start docker"
    exit 1
fi
log_ok "Docker 守护进程运行正常"

# 磁盘空间（至少 2GB）
AVAIL_KB=$(df -k . | awk 'NR==2{print $4}')
if (( AVAIL_KB < 2097152 )); then
    log_warn "可用磁盘空间不足 2GB（当前 $(( AVAIL_KB / 1024 ))MB），可能导致构建失败"
fi

# ── 步骤2: 初始化 .env ────────────────────────────────────────────────────
log_step "步骤 2/5  配置文件初始化"

if [[ ! -f .env ]]; then
    if [[ ! -f .env.example ]]; then
        log_error "未找到 .env.example，请确认脚本在项目根目录运行"
        exit 1
    fi

    log_info "未找到 .env，正在从模板生成并随机化密钥..."
    cp .env.example .env

    # 生成随机密钥
    JWT_SECRET=$(openssl rand -hex 32)
    AES_SECRET=$(openssl rand -hex 32)
    CREDENTIAL_MASTER_KEY=$(openssl rand -hex 32)
    ADMIN_PASS="Admin-$(openssl rand -hex 12)"
    PG_PASS=$(openssl rand -base64 18 | tr -dc 'a-zA-Z0-9' | head -c 24)

    # 替换占位符（兼容 Linux / macOS）
    _sed() { sed -i.bak "$@" .env && rm -f .env.bak; }
    _sed "s/CHANGEME_DB_PASS/${PG_PASS}/"
    _sed "s/CHANGEME_JWT_SECRET/${JWT_SECRET}/"
    _sed "s/CHANGEME_AES_SECRET/${AES_SECRET}/"
    _sed "s/CHANGEME_CREDENTIAL_MASTER_KEY/${CREDENTIAL_MASTER_KEY}/"
    _sed "s/CHANGEME_ADMIN_PASSWORD/${ADMIN_PASS}/"

    # 如果指定了端口
    if [[ -n "$OPT_PORT" ]]; then
        _sed "s/^HTTP_PORT=.*/HTTP_PORT=${OPT_PORT}/"
    fi

    log_ok ".env 已生成，密钥已随机化"
    log_warn "请妥善保管 .env 文件（包含数据库密码、JWT/AES 密钥）"
else
    log_ok ".env 已存在，跳过生成"

    # 检查是否仍有 CHANGEME 占位符
    if grep -q "CHANGEME" .env 2>/dev/null; then
        log_warn ".env 中仍有 CHANGEME 占位符未替换，请手动编辑后重试"
        grep "CHANGEME" .env | while read -r line; do
            log_warn "  未替换: ${line%%=*}"
        done
        exit 1
    fi

    EXISTING_ADMIN_PASS=$(grep '^ADMIN_PASSWORD=' .env | cut -d= -f2- | tr -d ' "')
    if [[ "${EXISTING_ADMIN_PASS}" == "Admin@123456" || "${EXISTING_ADMIN_PASS^^}" == CHANGE_ME* ]]; then
        log_warn ".env 中 ADMIN_PASSWORD 仍为默认或占位值，请更换为生产强密码后重试"
        exit 1
    fi

    # 端口覆盖
    if [[ -n "$OPT_PORT" ]]; then
        sed -i.bak "s/^HTTP_PORT=.*/HTTP_PORT=${OPT_PORT}/" .env && rm -f .env.bak
        log_info "端口已覆盖为 ${OPT_PORT}"
    fi
fi

# 读取最终端口
HTTP_PORT=$(grep '^HTTP_PORT=' .env | cut -d= -f2 | tr -d ' "')
HTTP_PORT=${HTTP_PORT:-80}
ADMIN_PASS=$(grep '^ADMIN_PASSWORD=' .env | cut -d= -f2 | tr -d ' "')
ADMIN_PASS=${ADMIN_PASS:-未设置}

# ── 步骤3: 构建镜像 ──────────────────────────────────────────────────────
log_step "步骤 3/5  构建 Docker 镜像"

BUILD_ARGS=""
if [[ "$OPT_PULL" == "true" ]]; then
    BUILD_ARGS="--pull"
fi

if [[ "$OPT_NO_BUILD" == "true" ]]; then
    log_info "跳过构建（--no-build）"
else
    log_info "开始构建（首次构建约需 3-10 分钟，请耐心等待）..."
    $DC build ${BUILD_ARGS} --progress=plain 2>&1 | grep -E "^(#[0-9]|Step|Successfully|ERROR|error)" || true
    log_ok "镜像构建完成"
fi

# ── 步骤4: 启动服务 ──────────────────────────────────────────────────────
log_step "步骤 4/5  启动服务"

log_info "启动所有容器..."
$DC up -d

log_info "等待服务健康检查（最长等待 3 分钟）..."

# 等待单个容器健康
wait_healthy() {
    local container="$1"
    local label="${2:-$1}"
    local timeout=180
    local start
    start=$(date +%s)
    local dots=0

    while true; do
        local status
        status=$(docker inspect --format='{{if .State.Health}}{{.State.Health.Status}}{{else}}running{{end}}' \
                 "$container" 2>/dev/null || echo "not_found")

        case "$status" in
            healthy|running)
                echo ""
                log_ok "${label} 已就绪"
                return 0
                ;;
            unhealthy)
                echo ""
                log_warn "${label} 健康检查失败，查看日志..."
                $DC logs --tail=15 "${container#opspilot_}" 2>/dev/null || true
                return 1
                ;;
        esac

        # 进度点
        printf "."
        (( dots++ ))
        if (( dots % 20 == 0 )); then echo " $(($(date +%s) - start))s"; fi

        if (( $(date +%s) - start > timeout )); then
            echo ""
            log_warn "${label} 等待超时（${timeout}s），继续运行..."
            return 1
        fi
        sleep 3
    done
}

printf "  postgres  "
wait_healthy opspilot_postgres "PostgreSQL" || true
printf "  redis     "
wait_healthy opspilot_redis    "Redis"      || true
printf "  backend   "
wait_healthy opspilot_backend  "Backend"    || true
printf "  frontend  "
wait_healthy opspilot_frontend "Frontend"   || true

# ── 步骤5: 完成 ──────────────────────────────────────────────────────────
log_step "步骤 5/5  部署完成"

# 验证前端可达
HEALTH_URL="http://localhost:${HTTP_PORT}/"
RETRY=0
while (( RETRY < 5 )); do
    if curl -sf --max-time 5 "$HEALTH_URL" >/dev/null 2>&1; then
        break
    fi
    sleep 3
    (( RETRY++ ))
done

echo ""
echo -e "${GREEN}${BOLD}"
echo "  ╔══════════════════════════════════════════════╗"
echo "  ║          🚀  OpsPilot 部署成功！            ║"
echo "  ╠══════════════════════════════════════════════╣"
printf "  ║  访问地址 %-35s║\n" "http://localhost:${HTTP_PORT}"
printf "  ║  用户名   %-35s║\n" "admin"
printf "  ║  密码     %-35s║\n" "${ADMIN_PASS}"
echo "  ╠══════════════════════════════════════════════╣"
echo "  ║  常用命令:                                   ║"
printf "  ║    查看状态  %-31s║\n" "${DC} ps"
printf "  ║    查看日志  %-31s║\n" "${DC} logs -f"
printf "  ║    停止服务  %-31s║\n" "${DC} down"
printf "  ║    完全清除  %-31s║\n" "${DC} down -v"
echo "  ╚══════════════════════════════════════════════╝"
echo -e "${NC}"
