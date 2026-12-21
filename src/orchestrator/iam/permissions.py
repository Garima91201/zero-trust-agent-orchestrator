PERMISSIONS: dict[str, set[str]] = {
    "viewer":   {"database.read", "file.read"},
    "operator": {"database.read", "file.read", "api.call"},
    "admin":    {"database.read", "database.write",
                 "file.read", "file.delete", "api.call"},
}