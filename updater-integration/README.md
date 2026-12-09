# 应用更新管理器接入说明

CloudShare 通过本机的 `fnos-update-manager` 完成自动更新：

- app_key：`cloudshare`
- 检查接口：`GET http://127.0.0.1:18080/api/check-update?app_key=cloudshare&current_version=<版本>&channel=stable`
- 安装接口：`POST http://127.0.0.1:18080/api/install-cloudshare`
- 本地安装令牌：`/vol1/@appdata/fnos-update-manager/.cloudshare_install_token`
- 更新包校验：SHA-256 必须匹配；安装前由更新器自动校验
- 升级流程：停止 CloudShare → install-fpk → 启动；若 fnOS 未替换包目录，则自动执行一次卸载/重装（保留 `/vol1/@appdata/cloudshare`），再启动
- 用户不需要手动下载 FPK、手动安装或手动卸载

`fnos-update-manager-main.py` 和 `ui/index.html` 是接入本应用时使用的已修改版本，供更新器升级后恢复补丁参考。更新器自身升级可能覆盖这些文件；升级后需要重新合入安装接口和「下载线路」展示改动。
