#!/bin/bash
# ==============================================================================
# HE THONG QUAN LY THONG TIN GIAO VIEN (CRUD TERMINAL INTERFACE)
# Tich hop quet khuon mat truc tiep tu Camera webcam khi them moi giao vien
# ==============================================================================

set -o pipefail

SCRIPT_DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" >/dev/null 2>&1 && pwd )"
DIR="$( cd "$SCRIPT_DIR/.." && pwd )"
BACKEND_URL="${API_URL:-${KIOSK_BACKEND_URL:-http://localhost:3000/api}}"

# Tim moi truong Python ho tro OpenCV va Face Recognition
if [ -x "/home/oc/Desktop/test/venv/bin/python" ]; then
    PYTHON_BIN="/home/oc/Desktop/test/venv/bin/python"
elif [ -x "$DIR/venv/bin/python" ]; then
    PYTHON_BIN="$DIR/venv/bin/python"
elif [ -x "$DIR/.venv/bin/python" ]; then
    PYTHON_BIN="$DIR/.venv/bin/python"
else
    PYTHON_BIN="python3"
fi

SCAN_FACE_SCRIPT="$DIR/kiosk/cli/scan_face_teacher.py"

# Kiem tra cong cu curl va jq
check_dependencies() {
    local missing=()
    command -v curl >/dev/null 2>&1 || missing+=("curl")
    command -v jq >/dev/null 2>&1 || missing+=("jq")
    if [ ${#missing[@]} -gt 0 ]; then
        echo "[LOI] Thieu cac cong cu can thiet: ${missing[*]}"
        echo "Cai dat bang lenh: sudo apt update && sudo apt install -y ${missing[*]}"
        exit 1
    fi
}

# In Header
print_header() {
    clear
    echo "================================================================================"
    echo "                      HE THONG QUAN LY GIAO VIEN"
    echo "================================================================================"
    echo ""
}

# Hien thi bang giao vien
render_teachers_table() {
    local json_data="$1"
    local count
    count=$(echo "$json_data" | jq 'length' 2>/dev/null || echo "0")

    if [ "$count" -eq 0 ] || [ "$json_data" = "[]" ] || [ -z "$json_data" ]; then
        echo ""
        echo "  [THONG BAO] Khong co du lieu giao vien nao."
        echo ""
        return
    fi

    echo ""
    echo "--------------------------------------------------------------------------------"
    printf "%-4s | %-12s | %-26s | %-12s | %-12s | %-36s\n" \
        "STT" "MA GV" "HO VA TEN" "VAI TRO" "KHUON MAT" "ID"
    echo "-----+--------------+----------------------------+--------------+--------------+--------------------------------------"

    local i=1
    while IFS= read -r row; do
        local id code name role emb
        id=$(echo "$row" | jq -r '.id // empty')
        code=$(echo "$row" | jq -r '.employeeCode // empty')
        name=$(echo "$row" | jq -r '.name // empty')
        role=$(echo "$row" | jq -r '.role // "teacher"')
        emb=$(echo "$row" | jq -r '.embeddingPath // empty')

        local role_str
        if [ "$role" = "admin" ]; then
            role_str="Admin"
        else
            role_str="Giang vien"
        fi

        local emb_str="Chua co"
        if [ -n "$emb" ] && [ "$emb" != "null" ]; then
            emb_str="Da co"
        fi

        printf "%-4d | %-12s | %-26s | %-12s | %-12s | %-36s\n" \
            "$i" "$code" "$name" "$role_str" "$emb_str" "$id"
        ((i++))
    done < <(echo "$json_data" | jq -c '.[]')

    echo "--------------------------------------------------------------------------------"
    echo "Tong so: ${count} giao vien."
    echo ""
}

# 1. Xem danh sach giao vien
cmd_list_teachers() {
    echo ""
    echo "=== DANH SACH GIAO VIEN ==="

    local res
    res=$(curl -s "${BACKEND_URL}/teachers")
    if ! echo "$res" | jq . >/dev/null 2>&1; then
        echo "[LOI] Khong the ket noi toi backend: $res"
        return 1
    fi

    render_teachers_table "$res"
}

# 2. Tim kiem giao vien
cmd_search_teachers() {
    local query="$1"
    if [ -z "$query" ]; then
        echo -n "Nhap tu khoa tim kiem (Ma GV, Ten hoac ID): "
        read -r query
    fi

    if [ -z "$query" ]; then
        echo "[CANH BAO] Tu khoa tim kiem khong duoc de trong."
        return
    fi

    echo ""
    echo "=== KET QUA TIM KIEM CHO: \"$query\" ==="

    # Kiem tra neu query la UUID
    if [[ "$query" =~ ^[0-9a-fA-F-]{36}$ ]]; then
        local res
        res=$(curl -s "${BACKEND_URL}/teachers/${query}")
        if echo "$res" | jq -e '.id' >/dev/null 2>&1; then
            render_teachers_table "[$res]"
            return
        fi
    fi

    # Thu tim theo ma chinh xac
    local res_code
    res_code=$(curl -s "${BACKEND_URL}/teachers/code/${query}")
    if echo "$res_code" | jq -e '.id' >/dev/null 2>&1; then
        render_teachers_table "[$res_code]"
        return
    fi

    # Tim kiem theo tu khoa
    local encoded_query
    encoded_query=$(python3 -c "import urllib.parse, sys; print(urllib.parse.quote(sys.argv[1]))" "$query")
    local res
    res=$(curl -s "${BACKEND_URL}/teachers?search=${encoded_query}")
    render_teachers_table "$res"
}

# 3. Them moi giao vien (Bat buoc quet khuon mat cung luc)
cmd_create_teacher() {
    local code="$1"
    local name="$2"
    local role="$3"

    echo ""
    echo "=== THEM MOI GIAO VIEN ==="

    if [ -z "$code" ]; then
        echo -n "  Nhap Ma GV (vi du: GV006): "
        read -r code
    fi
    code=$(echo "$code" | tr -d ' ' | tr '[:lower:]' '[:upper:]')
    if [ -z "$code" ]; then
        echo "[LOI] Ma GV khong duoc de trong."
        return 1
    fi

    # Kiem tra xem ma GV da ton tai tren backend chua
    local check_code
    check_code=$(curl -s "${BACKEND_URL}/teachers/code/${code}")
    if echo "$check_code" | jq -e '.id' >/dev/null 2>&1; then
        local exist_name
        exist_name=$(echo "$check_code" | jq -r '.name // "Chua ro"')
        echo ""
        echo "[LOI] Ma GV '${code}' da ton tai trong he thong! (Ten: ${exist_name})"
        echo "[THONG BAO] Khong the tao giao vien trung ma."
        return 1
    fi

    if [ -z "$name" ]; then
        echo -n "  Nhap Ho va Ten giao vien: "
        read -r name
    fi
    name=$(echo "$name" | sed 's/^[ \t]*//;s/[ \t]*$//')
    if [ -z "$name" ]; then
        echo "[LOI] Ho ten khong duoc de trong."
        return 1
    fi

    if [ -z "$role" ]; then
        echo "  Chon vai tro:"
        echo "    1) Giang vien (teacher) [Mac dinh]"
        echo "    2) Admin"
        echo -n "  Lua chon (1/2): "
        read -r role_choice
        case "$role_choice" in
            2|admin|Admin) role="admin" ;;
            *) role="teacher" ;;
        esac
    fi

    # --- BƯỚC QUÉT KHUÔN MẶT BẮT BUỘC ---
    echo ""
    echo "--------------------------------------------------------------------------------"
    echo "                      QUET KHUON MAT GIAO VIEN"
    echo "--------------------------------------------------------------------------------"
    echo "  Giao vien: ${name} (Ma GV: ${code})"
    echo "  He thong se mo Camera webcam de chup va trich xuat vector khuon mat AI."
    echo "  Yeu cau: Ngoi thang, nhin vao camera, giu khoang cach 0.5m - 0.8m."
    echo ""
    echo -n "  Nhan [Enter] de mo camera bat dau quet (hoac go 'q' de huy): "
    read -r confirm_scan

    if [[ "$confirm_scan" =~ ^[qQ]$ ]]; then
        echo "[THONG BAO] Nguoi dung da huy thao tac. Khong them giao vien."
        return 1
    fi

    echo ""
    echo "[*] Dang khoi dong Camera webcam..."

    local scan_output
    scan_output=$(PYTHONPATH="" "$PYTHON_BIN" "$SCAN_FACE_SCRIPT" "$code" "$name" 2>&1)
    local scan_exit_code=$?

    # In log cua tien trinh quet khuon mat
    echo "$scan_output"

    local emb_path
    emb_path=$(echo "$scan_output" | grep "^EMBEDDING_PATH=" | head -n1 | cut -d'=' -f2-)

    if [ $scan_exit_code -ne 0 ] || [ -z "$emb_path" ]; then
        echo ""
        echo "[LOI] Quet khuon mat that bai! Bat buoc phai quet duoc khuon mat de tao giao vien moi."
        echo "[THONG BAO] Da huy tao giao vien trong co so du lieu."
        return 1
    fi

    # Tao giao vien tren backend kem theo duong dan embeddingPath da quet
    local payload
    payload=$(jq -n \
        --arg ec "$code" \
        --arg nm "$name" \
        --arg rl "$role" \
        --arg emb "$emb_path" \
        '{employeeCode: $ec, name: $nm, role: $rl, embeddingPath: $emb}')

    local res http_code
    res=$(curl -s -w "\n%{http_code}" -X POST "${BACKEND_URL}/teachers" \
        -H "Content-Type: application/json" \
        -d "$payload")
    http_code=$(echo "$res" | tail -n1)
    body=$(echo "$res" | sed '$d')

    if [ "$http_code" = "201" ] || [ "$http_code" = "200" ]; then
        echo ""
        echo "[THANH CONG] Da them moi giao vien va quet khuon mat thanh cong:"
        render_teachers_table "[$body]"
        echo "  - File vector khuon mat: $emb_path"
        echo "  - File anh chan dung:    ${emb_path%.npy}.jpg"
    else
        local err_msg
        err_msg=$(echo "$body" | jq -r '.message // .error // "Loi khong xac dinh"')
        echo ""
        echo "[LOI] Them moi that bai (HTTP $http_code): $err_msg"
        # Xoa file anh neu luu backend that bai
        rm -f "$emb_path" "${emb_path%.npy}.jpg" 2>/dev/null
    fi
}

# 4. Sua thong tin giao vien
cmd_update_teacher() {
    local target="$1"

    echo ""
    echo "=== SUA THONG TIN GIAO VIEN ==="

    if [ -z "$target" ]; then
        echo -n "  Nhap Ma GV hoac ID can sua: "
        read -r target
    fi

    if [ -z "$target" ]; then
        echo "[LOI] Ban phai nhap Ma GV hoac ID."
        return 1
    fi

    local teacher_json
    if [[ "$target" =~ ^[0-9a-fA-F-]{36}$ ]]; then
        teacher_json=$(curl -s "${BACKEND_URL}/teachers/${target}")
    else
        teacher_json=$(curl -s "${BACKEND_URL}/teachers/code/${target}")
    fi

    local id cur_code cur_name cur_role
    id=$(echo "$teacher_json" | jq -r '.id // empty')
    if [ -z "$id" ]; then
        echo "[LOI] Khong tim thay giao vien voi thong tin: $target"
        return 1
    fi

    cur_code=$(echo "$teacher_json" | jq -r '.employeeCode')
    cur_name=$(echo "$teacher_json" | jq -r '.name')
    cur_role=$(echo "$teacher_json" | jq -r '.role')

    echo ""
    echo "  Thong tin hien tai:"
    echo "    - ID:        $id"
    echo "    - Ma GV:     $cur_code"
    echo "    - Ho va Ten: $cur_name"
    echo "    - Vai tro:   $cur_role"
    echo ""
    echo "  (Nhan Enter de giu nguyen gia tri cu)"

    echo -n "  Ma GV moi [${cur_code}]: "
    read -r new_code
    new_code="${new_code:-$cur_code}"
    new_code=$(echo "$new_code" | tr -d ' ' | tr '[:lower:]' '[:upper:]')

    echo -n "  Ho va Ten moi [${cur_name}]: "
    read -r new_name
    new_name="${new_name:-$cur_name}"
    new_name=$(echo "$new_name" | sed 's/^[ \t]*//;s/[ \t]*$//')

    echo -n "  Vai tro (teacher/admin) [${cur_role}]: "
    read -r new_role
    new_role="${new_role:-$cur_role}"

    local payload
    payload=$(jq -n \
        --arg ec "$new_code" \
        --arg nm "$new_name" \
        --arg rl "$new_role" \
        '{employeeCode: $ec, name: $nm, role: $rl}')

    local res http_code
    res=$(curl -s -w "\n%{http_code}" -X PATCH "${BACKEND_URL}/teachers/${id}" \
        -H "Content-Type: application/json" \
        -d "$payload")
    http_code=$(echo "$res" | tail -n1)
    body=$(echo "$res" | sed '$d')

    if [ "$http_code" = "200" ]; then
        echo ""
        echo "[THANH CONG] Cap nhat thong tin giao vien thanh cong:"
        render_teachers_table "[$body]"

        # Hoi quet lai khuon mat
        echo ""
        echo -n "  Ban co muon quet lai khuon mat cho giao vien nay khong? [y/N]: "
        read -r rescan_face
        if [[ "$rescan_face" =~ ^[yY]$ ]]; then
            echo ""
            echo "[*] Chuan bi mo Camera de quet lai khuon mat..."
            local scan_output scan_exit_code emb_path
            scan_output=$(PYTHONPATH="" "$PYTHON_BIN" "$SCAN_FACE_SCRIPT" "$new_code" "$new_name" 2>&1)
            scan_exit_code=$?
            echo "$scan_output"
            emb_path=$(echo "$scan_output" | grep "^EMBEDDING_PATH=" | head -n1 | cut -d'=' -f2-)
            if [ $scan_exit_code -eq 0 ] && [ -n "$emb_path" ]; then
                curl -s -X PATCH "${BACKEND_URL}/teachers/${id}/embedding" \
                    -H "Content-Type: application/json" \
                    -d "{\"embeddingPath\":\"$emb_path\"}" >/dev/null 2>&1
                echo "[+] Da cap nhat vector khuon mat moi thanh cong vao Database va RAM!"
            else
                echo "[CANH BAO] Quet mat that bai hoac bi huy, giu nguyen vector cu."
            fi
        fi
    else
        local err_msg
        err_msg=$(echo "$body" | jq -r '.message // .error // "Loi khong xac dinh"')
        echo ""
        echo "[LOI] Cap nhat that bai (HTTP $http_code): $err_msg"
    fi
}

# 5. Xoa giao vien
cmd_delete_teacher() {
    local target="$1"

    echo ""
    echo "=== XOA GIAO VIEN ==="

    if [ -z "$target" ]; then
        echo -n "  Nhap Ma GV hoac ID can xoa: "
        read -r target
    fi

    if [ -z "$target" ]; then
        echo "[LOI] Ban phai nhap Ma GV hoac ID."
        return 1
    fi

    local teacher_json
    if [[ "$target" =~ ^[0-9a-fA-F-]{36}$ ]]; then
        teacher_json=$(curl -s "${BACKEND_URL}/teachers/${target}")
    else
        teacher_json=$(curl -s "${BACKEND_URL}/teachers/code/${target}")
    fi

    local id code name
    id=$(echo "$teacher_json" | jq -r '.id // empty')
    if [ -z "$id" ]; then
        echo "[LOI] Khong tim thay giao vien: $target"
        return 1
    fi

    code=$(echo "$teacher_json" | jq -r '.employeeCode')
    name=$(echo "$teacher_json" | jq -r '.name')

    echo ""
    echo "  Thong tin giao vien se xoa:"
    echo "    - ID:        $id"
    echo "    - Ma GV:     $code"
    echo "    - Ho va Ten: $name"
    echo ""
    echo -n "  Xac nhan xoa giao vien nay khoi he thong? (y/N): "
    read -r confirm
    if [[ ! "$confirm" =~ ^[yY]$ ]]; then
        echo "[THONG BAO] Da huy thao tac xoa."
        return
    fi

    local res http_code
    res=$(curl -s -w "\n%{http_code}" -X DELETE "${BACKEND_URL}/teachers/${id}")
    http_code=$(echo "$res" | tail -n1)
    body=$(echo "$res" | sed '$d')

    if [ "$http_code" = "200" ]; then
        local msg
        msg=$(echo "$body" | jq -r '.message // "Da xoa giao vien thanh cong."')
        echo ""
        echo "[THANH CONG] $msg"

        # Don dep file khuon mat tren disk neu co
        rm -f "$DIR/kiosk/data/teachers/${code}_"* 2>/dev/null
        echo "[THONG BAO] Da don dep du lieu khuon mat cua giao vien tren disk."
    else
        local err_msg
        err_msg=$(echo "$body" | jq -r '.message // "Loi khong xac dinh"')
        echo ""
        echo "[LOI] Xoa that bai (HTTP $http_code): $err_msg"
    fi
}

# Menu tuong tac chinh
interactive_menu() {
    while true; do
        print_header
        echo "CHUC NANG:"
        echo "  [1] Danh sach giao vien"
        echo "  [2] Tim kiem giao vien (theo Ma GV hoac Ten)"
        echo "  [3] Them moi giao vien (quet khuon mat truc tiep)"
        echo "  [4] Sua thong tin giao vien"
        echo "  [5] Xoa giao vien"
        echo "  [0] Thoat"
        echo ""
        echo -n "Chon chuc nang (0-5): "
        read -r choice

        case "$choice" in
            1)
                cmd_list_teachers
                read -r -p "Nhan [Enter] de quay lai Menu..."
                ;;
            2)
                cmd_search_teachers
                read -r -p "Nhan [Enter] de quay lai Menu..."
                ;;
            3)
                cmd_create_teacher
                read -r -p "Nhan [Enter] de quay lai Menu..."
                ;;
            4)
                cmd_update_teacher
                read -r -p "Nhan [Enter] de quay lai Menu..."
                ;;
            5)
                cmd_delete_teacher
                read -r -p "Nhan [Enter] de quay lai Menu..."
                ;;
            0|q|Q|exit)
                echo ""
                echo "Ket thuc chuong trinh."
                exit 0
                ;;
            *)
                echo "[LOI] Lua chon khong hop le. Vui long chon lai."
                sleep 1
                ;;
        esac
    done
}

# Routing chinh
check_dependencies

if [ $# -eq 0 ]; then
    interactive_menu
else
    action="$1"
    shift
    case "$action" in
        list|ls)
            cmd_list_teachers
            ;;
        search|find)
            cmd_search_teachers "$1"
            ;;
        add|create)
            cmd_create_teacher "$1" "$2" "$3"
            ;;
        update|edit)
            cmd_update_teacher "$1"
            ;;
        delete|del|rm)
            cmd_delete_teacher "$1"
            ;;
        help|--help|-h)
            echo "Cach su dung CLI:"
            echo "  $0                               (Mo Menu tuong tac)"
            echo "  $0 list                          (Xem danh sach giao vien)"
            echo "  $0 search <tu_khoa>              (Tim kiem theo Ma GV hoac Ten)"
            echo "  $0 add <ma_gv> <ho_ten> [role]   (Them moi giao vien va quet khuon mat)"
            echo "  $0 update <ma_hoac_id>           (Sua thong tin giao vien)"
            echo "  $0 delete <ma_hoac_id>           (Xoa giao vien)"
            ;;
        *)
            echo "[LOI] Lenh khong hop le: $action"
            echo "Dung '$0 --help' de xem huong dan."
            exit 1
            ;;
    esac
fi
