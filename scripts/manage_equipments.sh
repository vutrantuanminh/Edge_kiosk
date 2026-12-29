#!/bin/bash
# ==============================================================================
# HE THONG QUAN LY DO DAC / THIET BI (CRUD TERMINAL INTERFACE)
# Tich hop quet the RFID moi dong thoi khi them vat dung
# ==============================================================================

set -o pipefail

SCRIPT_DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" >/dev/null 2>&1 && pwd )"
DIR="$( cd "$SCRIPT_DIR/.." && pwd )"
curl() {
    if [[ -n "${KIOSK_API_KEY:-}" ]]; then
        command curl -H "X-Kiosk-Key: $KIOSK_API_KEY" "$@"
    else
        command curl "$@"
    fi
}

BACKEND_URL="${API_URL:-${KIOSK_BACKEND_URL:-http://localhost:3002/api}}"

# Tim moi truong Python
if [ -x "/home/oc/Desktop/test/venv/bin/python" ]; then
    PYTHON_BIN="/home/oc/Desktop/test/venv/bin/python"
elif [ -x "$DIR/venv/bin/python" ]; then
    PYTHON_BIN="$DIR/venv/bin/python"
elif [ -x "$DIR/.venv/bin/python" ]; then
    PYTHON_BIN="$DIR/.venv/bin/python"
else
    PYTHON_BIN="python3"
fi

SCAN_RFID_SCRIPT="$DIR/kiosk/cli/scan_rfid_equipment.py"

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
    echo "                      HE THONG QUAN LY DO DAC / THIET BI"
    echo "================================================================================"
    echo ""
}

# Chuyen doi ma trang thai sang tieng Viet
format_status() {
    local st="$1"
    case "$st" in
        "available")   echo "San sang" ;;
        "borrowed")    echo "Dang muon" ;;
        "damaged")     echo "Bi hong" ;;
        "maintenance") echo "Bao tri" ;;
        "lost")        echo "That lac" ;;
        *)             echo "$st" ;;
    esac
}

# Hien thi bang thiet bi
render_equipments_table() {
    local json_data="$1"
    local count
    count=$(echo "$json_data" | jq 'length' 2>/dev/null || echo "0")

    if [ "$count" -eq 0 ] || [ "$json_data" = "[]" ] || [ -z "$json_data" ]; then
        echo ""
        echo "  [THONG BAO] Khong co du lieu thiet bi nao."
        echo ""
        return
    fi

    echo ""
    echo "------------------------------------------------------------------------------------------------------------------"
    printf "%-4s | %-16s | %-24s | %-10s | %-14s | %-10s | %-11s\n" \
        "STT" "EPC / MA THE" "TEN THIET BI" "LOAI" "GIANG DUONG" "PHONG" "TRANG THAI"
    echo "-----+------------------+--------------------------+------------+----------------+------------+-------------"

    local i=1
    while IFS= read -r row; do
        local id epc name eq_type status hall_code room
        id=$(echo "$row" | jq -r '.id // empty')
        epc=$(echo "$row" | jq -r '.epc // empty')
        name=$(echo "$row" | jq -r '.name // empty')
        eq_type=$(echo "$row" | jq -r '.type // empty')
        status=$(echo "$row" | jq -r '.status // "available"')
        hall_code=$(echo "$row" | jq -r '.lectureHall.code // "-"')
        room=$(echo "$row" | jq -r 'if .room then "P" + .room else "Chung tòa" end')

        local status_str
        status_str=$(format_status "$status")

        printf "%-4d | %-16.16s | %-24.24s | %-10.10s | %-14.14s | %-10.10s | %-11.11s\n" \
            "$i" "$epc" "$name" "$eq_type" "$hall_code" "$room" "$status_str"
        i=$((i + 1))
    done < <(echo "$json_data" | jq -c '.[]' 2>/dev/null)

    echo "------------------------------------------------------------------------------------------------------------------"
    echo "Tong cong: $count thiet bi"
    echo ""
}

# [1] Danh sach thiet bi
list_equipments() {
    echo "[*] Dang tai danh sach thiet bi tu Backend..."
    local res
    res=$(curl -s -w "\n%{http_code}" "$BACKEND_URL/equipments")
    local body
    body=$(echo "$res" | sed '$d')
    local http_code
    http_code=$(echo "$res" | tail -n1)

    if [ "$http_code" -ne 200 ]; then
        echo "[LOI] Khong the tai danh sach thiet bi (HTTP $http_code)"
        echo "$body"
        return 1
    fi

    render_equipments_table "$body"
}

# [2] Tim kiem thiet bi
search_equipments() {
    local keyword="$1"
    if [ -z "$keyword" ]; then
        read -r -p "Nhap tu khoa tim kiem (Ten, EPC hoac Loai): " keyword
    fi

    if [ -z "$keyword" ]; then
        echo "[LOI] Tu khoa tim kiem khong duoc de trong."
        return 1
    fi

    echo "[*] Dang tim kiem thiet bi voi tu khoa: '$keyword'..."
    local encoded_kw
    encoded_kw=$(python3 -c "import urllib.parse, sys; print(urllib.parse.quote(sys.argv[1]))" "$keyword")

    local res
    res=$(curl -s -w "\n%{http_code}" "$BACKEND_URL/equipments?search=$encoded_kw")
    local body
    body=$(echo "$res" | sed '$d')
    local http_code
    http_code=$(echo "$res" | tail -n1)

    if [ "$http_code" -ne 200 ]; then
        echo "[LOI] Tra cuu that bai (HTTP $http_code)"
        echo "$body"
        return 1
    fi

    render_equipments_table "$body"
}

# [3] Them moi thiet bi (quet the RFID moi dong thoi)
add_equipment() {
    echo "================================================================================"
    echo "                   THEM MOI THIET BI & QUET THE RFID DONG THOI"
    echo "================================================================================"
    echo ""

    local name=""
    while [ -z "$name" ]; do
        read -r -p "Nhap Ten thiet bi (vi du: Micro Sony #1): " name
        name=$(echo "$name" | xargs)
        if [ -z "$name" ]; then
            echo "[LOI] Ten thiet bi khong duoc de trong. Vui long nhap lai."
        fi
    done

    echo ""
    echo "Chon loai thiet bi:"
    echo "  [1] Microphone"
    echo "  [2] HDMI"
    echo "  [3] Remote"
    echo "  [4] Adapter"
    echo "  [5] But trinh chieu"
    echo "  [6] Nhap tuy chon khac"
    read -r -p "Chon [1-6] (Mac dinh [1]): " type_choice

    local eq_type="Microphone"
    case "$type_choice" in
        "1"|"") eq_type="Microphone" ;;
        "2") eq_type="HDMI" ;;
        "3") eq_type="Remote" ;;
        "4") eq_type="Adapter" ;;
        "5") eq_type="Laser Pointer" ;;
        "6")
            read -r -p "Nhap ten loai thiet bi: " custom_type
            custom_type=$(echo "$custom_type" | xargs)
            if [ -n "$custom_type" ]; then
                eq_type="$custom_type"
            fi
            ;;
        *) eq_type="Microphone" ;;
    esac

    local notes=""
    read -r -p "Ghi chu (tuy chon, Enter de bo qua): " notes
    notes=$(echo "$notes" | xargs)

    # Chon Giang duong / Toa nha
    echo ""
    echo "[*] Dang tai danh sach Giang duong / Toa nha tu Backend..."
    local halls_json
    halls_json=$(curl -s "$BACKEND_URL/lecture-halls" 2>/dev/null)
    local selected_hall_id=""
    local selected_hall_code=""
    if [ -n "$halls_json" ] && [ "$halls_json" != "[]" ]; then
        echo "Chon Giang duong / Toa nha luu tru:"
        local h_idx=1
        while IFS= read -r h_row; do
            local h_c h_n
            h_c=$(echo "$h_row" | jq -r '.code')
            h_n=$(echo "$h_row" | jq -r '.name')
            printf "  [%2d] %-18s (%s)\n" "$h_idx" "$h_n" "$h_c"
            h_idx=$((h_idx + 1))
        done < <(echo "$halls_json" | jq -c '.[]')

        read -r -p "Chon so thu tu Giang duong (Enter chon [1]): " hall_choice
        hall_choice=${hall_choice:-1}
        selected_hall_id=$(echo "$halls_json" | jq -r ".[$((hall_choice - 1))].id // empty")
        selected_hall_code=$(echo "$halls_json" | jq -r ".[$((hall_choice - 1))].code // empty")
    fi

    # Chon Pham vi phong / Chung toa
    echo ""
    echo "Pham vi su dung cua thiet bi:"
    echo "  [1] Gan co dinh theo Phong cu the (Micro, Cap HDMI...)"
    echo "  [2] Dung chung ca Toa nha (Dieu khien, Remote, Adapter...)"
    local default_scope="1"
    if [ "$eq_type" = "Remote" ] || [ "$eq_type" = "Adapter" ]; then
        default_scope="2"
    fi
    read -r -p "Chon pham vi [1-2] (Mac dinh [$default_scope]): " scope_choice
    scope_choice=${scope_choice:-$default_scope}

    local eq_room=""
    if [ "$scope_choice" = "1" ]; then
        read -r -p "Nhap so phong (VD: 101, 102, 201...): " eq_room
        eq_room=$(echo "$eq_room" | xargs)
    fi

    echo ""
    echo "--------------------------------------------------------------------------------"
    echo "[*] THONG TIN THIET BI KHOI TAO:"
    echo "    Ten thiet bi : $name"
    echo "    Loai         : $eq_type"
    echo "    Giang duong  : ${selected_hall_code:-Mac dinh}"
    echo "    Pham vi      : $([ -n "$eq_room" ] && echo "Phong $eq_room" || echo "Dung chung ca toa")"
    echo "    Ghi chu      : ${notes:-Khong co}"
    echo "--------------------------------------------------------------------------------"
    echo "[*] TIEP THEO: TIEN HANH QUET THE RFID MOI CHO THIET BI..."
    echo ""

    # Kiem tra file script quet the
    if [ ! -f "$SCAN_RFID_SCRIPT" ]; then
        echo "[LOI] Khong tim thay script quet the tai: $SCAN_RFID_SCRIPT"
        return 1
    fi

    # Thuc thi module quet the RFID
    local scan_output
    local scan_status
    local tmp_scan_log
    tmp_scan_log=$(mktemp)

    PYTHONPATH="" "$PYTHON_BIN" "$SCAN_RFID_SCRIPT" \
        --name "$name" \
        --type "$eq_type" \
        --api-url "$BACKEND_URL" 2>&1 | tee "$tmp_scan_log"

    scan_status=${PIPESTATUS[0]}

    if [ "$scan_status" -ne 0 ]; then
        echo ""
        echo "[LOI] Quet the RFID that bai hoac da bi huy."
        rm -f "$tmp_scan_log"
        return 1
    fi

    local scanned_epc
    scanned_epc=$(grep -E "^RFID_EPC=" "$tmp_scan_log" | head -n1 | cut -d'=' -f2- | tr -d '\r\n')
    rm -f "$tmp_scan_log"

    if [ -z "$scanned_epc" ]; then
        echo "[LOI] Khong trich xuat duoc ma the RFID hop le tu bo doc."
        return 1
    fi

    echo ""
    echo "[*] Da xac nhan ma the RFID: [$scanned_epc]"
    echo "[*] Dang luu thiet bi vao he thong co so du lieu..."

    local payload
    payload=$(jq -n \
        --arg epc "$scanned_epc" \
        --arg name "$name" \
        --arg type "$eq_type" \
        --arg hallId "$selected_hall_id" \
        --arg room "$eq_room" \
        --arg notes "$notes" \
        '{
            epc: $epc,
            name: $name,
            type: $type,
            lectureHallId: (if $hallId != "" then $hallId else null end),
            room: (if $room != "" then $room else null end),
            notes: (if $notes != "" then $notes else null end)
        }')

    local res
    res=$(curl -s -w "\n%{http_code}" -X POST \
        -H "Content-Type: application/json" \
        -d "$payload" \
        "$BACKEND_URL/equipments")

    local body
    body=$(echo "$res" | sed '$d')
    local http_code
    http_code=$(echo "$res" | tail -n1)

    if [ "$http_code" -eq 201 ] || [ "$http_code" -eq 200 ]; then
        local new_id
        new_id=$(echo "$body" | jq -r '.id // empty')
        echo ""
        echo "================================================================================"
        echo "[THANH CONG] Da them moi thiet bi thanh cong vao he thong!"
        echo "  ID          : $new_id"
        echo "  Ten thiet bi: $name"
        echo "  Loai        : $eq_type"
        echo "  Ma the RFID : $scanned_epc"
        echo "================================================================================"
        echo ""
    else
        echo ""
        echo "[LOI] Khong the them thiet bi vao Backend (HTTP $http_code)"
        echo "$body" | jq -r '.message // .' 2>/dev/null || echo "$body"
        return 1
    fi
}

# [4] Cap nhat thong tin thiet bi
update_equipment() {
    local target="$1"
    if [ -z "$target" ]; then
        read -r -p "Nhap ID hoac Ma the EPC cua thiet bi can sua: " target
    fi

    target=$(echo "$target" | xargs)
    if [ -z "$target" ]; then
        echo "[LOI] ID / EPC khong duoc de trong."
        return 1
    fi

    # Tim thiet bi theo ID hoac EPC
    local eq_json=""
    local check_res
    check_res=$(curl -s -w "\n%{http_code}" "$BACKEND_URL/equipments/epc/$target")
    local check_code
    check_code=$(echo "$check_res" | tail -n1)

    if [ "$check_code" -eq 200 ]; then
        eq_json=$(echo "$check_res" | sed '$d')
    else
        check_res=$(curl -s -w "\n%{http_code}" "$BACKEND_URL/equipments/$target")
        check_code=$(echo "$check_res" | tail -n1)
        if [ "$check_code" -eq 200 ]; then
            eq_json=$(echo "$check_res" | sed '$d')
        fi
    fi

    if [ -z "$eq_json" ]; then
        echo "[LOI] Khong tim thay thiet bi voi ID hoac EPC: '$target'"
        return 1
    fi

    local id cur_epc cur_name cur_type cur_status cur_notes
    id=$(echo "$eq_json" | jq -r '.id')
    cur_epc=$(echo "$eq_json" | jq -r '.epc')
    cur_name=$(echo "$eq_json" | jq -r '.name')
    cur_type=$(echo "$eq_json" | jq -r '.type')
    cur_status=$(echo "$eq_json" | jq -r '.status')
    cur_notes=$(echo "$eq_json" | jq -r '.notes // empty')

    echo "--------------------------------------------------------------------------------"
    echo "THONG TIN HIEN TAI:"
    echo "  ID          : $id"
    echo "  EPC / The   : $cur_epc"
    echo "  Ten thiet bi: $cur_name"
    echo "  Loai        : $cur_type"
    echo "  Trang thai  : $(format_status "$cur_status")"
    echo "  Ghi chu     : ${cur_notes:-Khong co}"
    echo "--------------------------------------------------------------------------------"
    echo "(Nhan Enter neu muon giu nguyen gia tri cu)"
    echo ""

    read -r -p "Ten moi [$cur_name]: " new_name
    new_name=$(echo "$new_name" | xargs)
    [ -z "$new_name" ] && new_name="$cur_name"

    read -r -p "Loai moi [$cur_type]: " new_type
    new_type=$(echo "$new_type" | xargs)
    [ -z "$new_type" ] && new_type="$cur_type"

    read -r -p "Ghi chu moi [${cur_notes:-Khong co}]: " new_notes
    new_notes=$(echo "$new_notes" | xargs)
    if [ -z "$new_notes" ] && [ -n "$cur_notes" ]; then
        new_notes="$cur_notes"
    fi

    echo ""
    echo "Cap nhat trang thai:"
    echo "  [1] San sang (available)"
    echo "  [2] Dang muon (borrowed)"
    echo "  [3] Bi hong (damaged)"
    echo "  [4] Bao tri (maintenance)"
    echo "  [5] That lac (lost)"
    echo "  [0] Giu nguyen ($(format_status "$cur_status"))"
    read -r -p "Chon [0-5] (Mac dinh [0]): " st_choice

    local new_status="$cur_status"
    case "$st_choice" in
        "1") new_status="available" ;;
        "2") new_status="borrowed" ;;
        "3") new_status="damaged" ;;
        "4") new_status="maintenance" ;;
        "5") new_status="lost" ;;
        *)   new_status="$cur_status" ;;
    esac

    local update_epc="$cur_epc"
    read -r -p "Ban co muon quet / doi ma the RFID khong? [y/N]: " change_tag
    if [[ "$change_tag" =~ ^[yY]$ ]]; then
        local tmp_scan_log
        tmp_scan_log=$(mktemp)
        PYTHONPATH="" "$PYTHON_BIN" "$SCAN_RFID_SCRIPT" \
            --name "$new_name" \
            --type "$new_type" \
            --api-url "$BACKEND_URL" 2>&1 | tee "$tmp_scan_log"

        local scan_status=${PIPESTATUS[0]}
        if [ "$scan_status" -eq 0 ]; then
            local scanned_new_epc
            scanned_new_epc=$(grep -E "^RFID_EPC=" "$tmp_scan_log" | head -n1 | cut -d'=' -f2- | tr -d '\r\n')
            if [ -n "$scanned_new_epc" ]; then
                update_epc="$scanned_new_epc"
                echo "[+] Da cap nhat ma the moi: $update_epc"
            fi
        else
            echo "[THONG BAO] Giu nguyen ma the cu: $cur_epc"
        fi
        rm -f "$tmp_scan_log"
    fi

    # Build update payload
    local patch_payload
    patch_payload=$(jq -n \
        --arg epc "$update_epc" \
        --arg name "$new_name" \
        --arg type "$new_type" \
        --arg status "$new_status" \
        --arg notes "$new_notes" \
        '{epc: $epc, name: $name, type: $type, status: $status, notes: $notes}')

    local res
    res=$(curl -s -w "\n%{http_code}" -X PATCH \
        -H "Content-Type: application/json" \
        -d "$patch_payload" \
        "$BACKEND_URL/equipments/$id")

    local body
    body=$(echo "$res" | sed '$d')
    local http_code
    http_code=$(echo "$res" | tail -n1)

    if [ "$http_code" -eq 200 ]; then
        echo ""
        echo "[THANH CONG] Da cap nhat thong tin thiet bi thanh cong!"
        echo "  Ten       : $new_name"
        echo "  Loai      : $new_type"
        echo "  Trang thai: $(format_status "$new_status")"
        echo "  EPC / The : $update_epc"
        echo ""
    else
        echo ""
        echo "[LOI] Khong the cap nhat thiet bi (HTTP $http_code)"
        echo "$body" | jq -r '.message // .' 2>/dev/null || echo "$body"
        return 1
    fi
}

# [5] Xoa thiet bi
delete_equipment() {
    local target="$1"
    if [ -z "$target" ]; then
        read -r -p "Nhap ID hoac Ma the EPC cua thiet bi can xoa: " target
    fi

    target=$(echo "$target" | xargs)
    if [ -z "$target" ]; then
        echo "[LOI] ID / EPC khong duoc de trong."
        return 1
    fi

    # Tim thiet bi
    local eq_json=""
    local check_res
    check_res=$(curl -s -w "\n%{http_code}" "$BACKEND_URL/equipments/epc/$target")
    local check_code
    check_code=$(echo "$check_res" | tail -n1)

    if [ "$check_code" -eq 200 ]; then
        eq_json=$(echo "$check_res" | sed '$d')
    else
        check_res=$(curl -s -w "\n%{http_code}" "$BACKEND_URL/equipments/$target")
        check_code=$(echo "$check_res" | tail -n1)
        if [ "$check_code" -eq 200 ]; then
            eq_json=$(echo "$check_res" | sed '$d')
        fi
    fi

    if [ -z "$eq_json" ]; then
        echo "[LOI] Khong tim thay thiet bi voi ID hoac EPC: '$target'"
        return 1
    fi

    local id epc name eq_type status
    id=$(echo "$eq_json" | jq -r '.id')
    epc=$(echo "$eq_json" | jq -r '.epc')
    name=$(echo "$eq_json" | jq -r '.name')
    eq_type=$(echo "$eq_json" | jq -r '.type')
    status=$(echo "$eq_json" | jq -r '.status')

    echo "--------------------------------------------------------------------------------"
    echo "THIET BI DUOC CHON DE XOA:"
    echo "  ID          : $id"
    echo "  Ten thiet bi: $name"
    echo "  Loai        : $eq_type"
    echo "  Ma the RFID : $epc"
    echo "  Trang thai  : $(format_status "$status")"
    echo "--------------------------------------------------------------------------------"

    read -r -p "Ban co chac chan muon xoa thiet bi nay khoi he thong? [y/N]: " confirm
    if [[ ! "$confirm" =~ ^[yY]$ ]]; then
        echo "[HUY] Da huy thao tac xoa."
        return 0
    fi

    echo "[*] Dang tien hanh xoa thiet bi khoi he thong..."
    local res
    res=$(curl -s -w "\n%{http_code}" -X DELETE "$BACKEND_URL/equipments/$id")
    local body
    body=$(echo "$res" | sed '$d')
    local http_code
    http_code=$(echo "$res" | tail -n1)

    if [ "$http_code" -eq 200 ] || [ "$http_code" -eq 204 ]; then
        echo ""
        echo "[THANH CONG] Da xoa thiet bi '$name' (EPC: $epc) khoi he thong."
        echo ""
    else
        echo ""
        echo "[LOI] Khong the xoa thiet bi (HTTP $http_code)"
        echo "$body" | jq -r '.message // .' 2>/dev/null || echo "$body"
        return 1
    fi
}

# Menu tuong tac
interactive_menu() {
    while true; do
        print_header
        echo "LUA CHON CHUC NANG:"
        echo "  [1] Danh sach tat ca do dac / thiet bi"
        echo "  [2] Tim kiem thiet bi (theo ten, EPC hoac loai)"
        echo "  [3] Them moi do dac (quet the RFID moi dong thoi)"
        echo "  [4] Cap nhat thong tin thiet bi (ten, loai, ghi chu, ma the)"
        echo "  [5] Xoa thiet bi khoi he thong"
        echo "  [0] Thoat"
        echo "--------------------------------------------------------------------------------"
        read -r -p "Nhap lua chon cua ban [0-5]: " choice

        case "$choice" in
            1)
                echo ""
                list_equipments
                read -r -p "Nhan Enter de tiep tuc..." _
                ;;
            2)
                echo ""
                search_equipments
                read -r -p "Nhan Enter de tiep tuc..." _
                ;;
            3)
                echo ""
                add_equipment
                read -r -p "Nhan Enter de tiep tuc..." _
                ;;
            4)
                echo ""
                update_equipment
                read -r -p "Nhan Enter de tiep tuc..." _
                ;;
            5)
                echo ""
                delete_equipment
                read -r -p "Nhan Enter de tiep tuc..." _
                ;;
            0)
                echo ""
                echo "Tam biet!"
                exit 0
                ;;
            *)
                echo "[LOI] Lua chon khong hop le. Vui long chon tu 0 den 5."
                sleep 1.5
                ;;
        esac
    done
}

# Ham main
main() {
    check_dependencies

    # Xu ly tham so dong lenh truc tiep
    local cmd="$1"
    shift || true

    case "$cmd" in
        "list"|"ls")
            list_equipments
            ;;
        "search"|"find")
            search_equipments "$1"
            ;;
        "add"|"create"|"new")
            add_equipment
            ;;
        "update"|"edit")
            update_equipment "$1"
            ;;
        "delete"|"del"|"rm")
            delete_equipment "$1"
            ;;
        "help"|"-h"|"--help")
            echo "Su dung: $0 [list | search <kw> | add | update <id/epc> | delete <id/epc>]"
            echo "Neu khong co tham so, chuong trinh se chay giao dien menu tuong tac."
            ;;
        "")
            interactive_menu
            ;;
        *)
            echo "[LOI] Lenh khong hop le: '$cmd'"
            echo "Chay '$0 help' de xem huong dan su dung."
            exit 1
            ;;
    esac
}

main "$@"
