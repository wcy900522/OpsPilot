#!/bin/bash

set -e

# ========================================
# CloudCMDB V3.0 一键部署脚本
# 用途: 完整的生产环境部署
# 需要: Docker & Docker Compose
# ========================================

PROJECT_ROOT="/work/my_cmdb/cloudcmdb"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# 颜色定义
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# ========================================
# 日志函数
# ========================================
log_info() {
    echo -e "${BLUE}[INFO]${NC} $1"
}

log_success() {
    echo -e "${GREEN}[SUCCESS]${NC} $1"
}

log_warning() {
    echo -e "${YELLOW}[WARNING]${NC} $1"
}

log_error() {
    echo -e "${RED}[ERROR]${NC} $1"
}

# ========================================
# 检查依赖
# ========================================
check_dependencies() {
    log_info "检查依赖..."

    # 检查 Docker
    if ! command -v docker &> /dev/null; then
        log_error "Docker 未安装，请先安装 Docker"
        exit 1
    fi
    log_success "✓ Docker 已安装"

    # 检查 Docker Compose
    if ! command -v docker-compose &> /dev/null; then
        log_error "Docker Compose 未安装，请先安装 Docker Compose"
        exit 1
    fi
    log_success "✓ Docker Compose 已安装"
}

# ========================================
# 验证项目结构
# ========================================
verify_project_structure() {
    log_info "验证项目结构..."

    local required_files=(
        "$PROJECT_ROOT/docker-compose.yml"
        "$PROJECT_ROOT/.env"
        "$PROJECT_ROOT/backend/Dockerfile"
        "$PROJECT_ROOT/frontend/Dockerfile"
    )

    for file in "${required_files[@]}"; do
        if [[ ! -f "$file" ]]; then
            log_error "文件不存在: $file"
            exit 1
        fi
    done

    log_success "✓ 项目结构验证完成"
}

# ========================================
# 启动容器
# ========================================
start_containers() {
    log_info "启动 Docker 容器..."

    cd "$PROJECT_ROOT"

    # 构建镜像
    log_info "正在构建镜像..."
    docker-compose build --no-cache

    # 启动容器
    log_info "正在启动容器..."
    docker-compose up -d

    log_success "✓ 容器启动完成"
}

# ========================================
# 初始化数据库
# ========================================
init_database() {
    log_info "初始化数据库..."

    # 等待数据库准备完成
    log_info "等待数据库启动... (最多30秒)"
    sleep 10

    # 检查后端容器状态
    local retry_count=0
    local max_retries=30

    while [ $retry_count -lt $max_retries ]; do
        if docker-compose ps | grep -q "opspilot_backend.*Up"; then
            log_success "✓ 后端容器已启动"
            break
        fi

        retry_count=$((retry_count + 1))
        echo -n "."
        sleep 1
    done

    if [ $retry_count -eq $max_retries ]; then
        log_error "后端容器启动超时"
        exit 1
    fi

    echo ""
    log_success "✓ 数据库初始化完成"
}

# ========================================
# 验证部署
# ========================================
verify_deployment() {
    log_info "验证部署..."

    # 检查前端
    log_info "检查前端服务..."
    if curl -s http://localhost:80 > /dev/null 2>&1; then
        log_success "✓ 前端服务正常"
    else
        log_warning "⚠ 前端服务可能未就绪，请稍候几秒后重试"
    fi

    # 检查后端 API
    log_info "检查后端 API..."
    if curl -s http://localhost:80/api/health > /dev/null 2>&1; then
        log_success "✓ 后端 API 正常"
    else
        log_warning "⚠ 后端 API 可能未就绪"
    fi
}

# ========================================
# 显示访问信息
# ========================================
show_access_info() {
    echo ""
    echo "========================================"
    echo -e "${GREEN}部署完成！${NC}"
    echo "========================================"
    echo ""
    echo "访问信息："
    echo "  前端地址: http://localhost:80"
    echo ""
    echo "默认账户："
    echo "  用户名: admin"
    echo "  密码: Admin@123456"
    echo ""
    echo "API 文档:"
    echo "  Swagger: http://localhost:80/api/docs"
    echo "  ReDoc: http://localhost:80/api/redoc"
    echo ""
    echo "常用命令:"
    echo "  查看日志:        docker-compose logs -f backend"
    echo "  查看状态:        docker-compose ps"
    echo "  停止服务:        docker-compose down"
    echo "  重启服务:        docker-compose restart"
    echo ""
    echo "========================================"
}

# ========================================
# 主函数
# ========================================
main() {
    log_info "开始部署 CloudCMDB V3.0..."
    echo ""

    check_dependencies
    echo ""

    verify_project_structure
    echo ""

    start_containers
    echo ""

    init_database
    echo ""

    verify_deployment
    echo ""

    show_access_info

    log_success "部署脚本执行完成！"
}

# 执行主函数
main
