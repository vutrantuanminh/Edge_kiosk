/**
 * Seed script — tạo dữ liệu mẫu theo kiến trúc mới:
 *   - Admins: admin1, admin2 (độc lập, không khóa ngoại)
 *   - Giảng đường: GDA, GDB, GDC
 *   - Cán bộ quản lý: CB001 (GDA), CB002 (GDB), CB003 (GDC)
 *   - Giáo viên: GV001 - GV005, GV007 (liên kết với CB001)
 *   - Thiết bị: Lưu trữ cố định tại Giảng đường A do CB001 quản lý
 */
import 'reflect-metadata';
import * as dotenv from 'dotenv';
dotenv.config();

import { DataSource } from 'typeorm';
import { Admin } from '../admins/admin.entity.js';
import { SuperManager } from '../super-managers/super-manager.entity.js';
import { LectureHall } from '../lecture-halls/lecture-hall.entity.js';
import { Manager, ManagerStatus } from '../managers/manager.entity.js';
import { Teacher, TeacherRole, TeacherStatus } from '../teachers/teacher.entity.js';
import { Equipment, EquipmentStatus } from '../equipments/equipment.entity.js';
import { EquipmentIncident } from '../equipments/equipment-incident.entity.js';
import { Transaction } from '../transactions/transaction.entity.js';
import { TransactionItem } from '../transactions/transaction-item.entity.js';

const ds = new DataSource({
  type: 'postgres',
  host: process.env.DB_HOST ?? 'localhost',
  port: parseInt(process.env.DB_PORT ?? '5432', 10),
  username: process.env.DB_USERNAME ?? 'postgres',
  password: process.env.DB_PASSWORD ?? 'postgres',
  database: process.env.DB_NAME ?? 'kiosk_db',
  entities: [
    Admin,
    SuperManager,
    LectureHall,
    Manager,
    Teacher,
    Equipment,
    EquipmentIncident,
    Transaction,
    TransactionItem,
  ],
  synchronize: true,
  logging: false,
});

const ADMINS = [
  { username: 'admin1', fullName: 'Quản Trị Viên 1', note: 'Người sửa code / Quản trị hệ thống' },
  { username: 'admin2', fullName: 'Quản Trị Viên 2', note: 'Quản trị kỹ thuật dự phòng' },
];

const SUPER_MANAGERS = [
  {
    username: 'quantritong',
    fullName: 'Quản Lý Tổng Hệ Thống',
    phone: '0988888888',
    email: 'admin.tong@hust.edu.vn',
    note: 'Quản lý tổng tiếp quản Web Admin toàn bộ các tòa nhà',
  },
];

const LECTURE_HALLS = [
  { code: 'A1', name: 'Giảng đường A1', location: 'Tòa A' },
  { code: 'A2', name: 'Giảng đường A2', location: 'Tòa A' },
  { code: 'A3', name: 'Giảng đường A3', location: 'Tòa A' },
  { code: 'B1', name: 'Giảng đường B1', location: 'Tòa B' },
  { code: 'B2', name: 'Giảng đường B2', location: 'Tòa B' },
  { code: 'B3', name: 'Giảng đường B3', location: 'Tòa B' },
  { code: 'C1', name: 'Giảng đường C1', location: 'Tòa C' },
  { code: 'C2', name: 'Giảng đường C2', location: 'Tòa C' },
  { code: 'C3', name: 'Giảng đường C3', location: 'Tòa C' },
  { code: 'D1', name: 'Giảng đường D1', location: 'Tòa D' },
  { code: 'D2', name: 'Giảng đường D2', location: 'Tòa D' },
  { code: 'D3', name: 'Giảng đường D3', location: 'Tòa D' },
  { code: 'GDA', name: 'Giảng đường A', location: 'Tòa nhà A1 - Khu giảng đường chính' },
  { code: 'GDB', name: 'Giảng đường B', location: 'Tòa nhà B2 - Khu phòng học thực hành' },
  { code: 'GDC', name: 'Giảng đường C', location: 'Tòa nhà C3 - Trung tâm Công nghệ' },
];

const MANAGERS = [
  { managerCode: 'CB001', fullName: 'Nguyễn Văn Quản Lý A', hallCode: 'GDA', phone: '0901234567', rfidCardEpc: 'EPC-MGR-001' },
  { managerCode: 'CB002', fullName: 'Lê Thị Quản Lý B', hallCode: 'GDB', phone: '0912345678', rfidCardEpc: 'EPC-MGR-002' },
  { managerCode: 'CB003', fullName: 'Phạm Văn Quản Lý C', hallCode: 'GDC', phone: '0923456789', rfidCardEpc: 'EPC-MGR-003' },
];

const TEACHERS = [
  { employeeCode: 'GV001', name: 'Nguyễn Văn An', role: TeacherRole.TEACHER, department: 'Công nghệ Thông tin' },
  { employeeCode: 'GV002', name: 'Trần Thị Bình', role: TeacherRole.TEACHER, department: 'Điện tử Viễn thông' },
  { employeeCode: 'GV003', name: 'Lê Minh Cường', role: TeacherRole.TEACHER, department: 'Cơ khí' },
  { employeeCode: 'GV004', name: 'Phạm Thị Dung', role: TeacherRole.TEACHER, department: 'Khoa học Cơ bản' },
  { employeeCode: 'GV005', name: 'Hoàng Văn Em', role: TeacherRole.TEACHER, department: 'Ngoại ngữ' },
];

const EQUIPMENTS = [
  { epc: 'EPC-MICRO-001', name: 'Micro #1', type: 'Microphone' },
  { epc: 'EPC-MICRO-002', name: 'Micro #2', type: 'Microphone' },
  { epc: 'EPC-MICRO-003', name: 'Micro #3', type: 'Microphone' },
  { epc: 'EPC-HDMI-001', name: 'HDMI Cable #1', type: 'HDMI' },
  { epc: 'EPC-HDMI-002', name: 'HDMI Cable #2', type: 'HDMI' },
  { epc: 'EPC-REMOTE-001', name: 'Remote #1', type: 'Remote' },
  { epc: 'EPC-REMOTE-002', name: 'Remote #2', type: 'Remote' },
  { epc: 'EPC-ADAPTER-001', name: 'Adapter #1', type: 'Adapter' },
];

async function seed() {
  await ds.initialize();
  console.log('✅ Connected to database:', process.env.DB_NAME);

  const adminRepo = ds.getRepository(Admin);
  const superManagerRepo = ds.getRepository(SuperManager);
  const hallRepo = ds.getRepository(LectureHall);
  const managerRepo = ds.getRepository(Manager);
  const teacherRepo = ds.getRepository(Teacher);
  const equipmentRepo = ds.getRepository(Equipment);

  // 1. Seed Admins (Độc lập, không khóa ngoại)
  for (const a of ADMINS) {
    const exists = await adminRepo.findOneBy({ username: a.username });
    if (!exists) {
      await adminRepo.save(adminRepo.create(a));
    }
  }
  console.log(`✅ Seeded ${ADMINS.length} admins (admin1, admin2)`);

  // 1b. Seed SuperManagers (Quản lý tổng tiếp quản Web Admin)
  for (const sm of SUPER_MANAGERS) {
    const exists = await superManagerRepo.findOneBy({ username: sm.username });
    if (!exists) {
      await superManagerRepo.save(superManagerRepo.create(sm));
    }
  }
  console.log(`✅ Seeded ${SUPER_MANAGERS.length} super managers (quantritong)`);

  // 2. Seed Giảng đường
  const hallsByCode: Record<string, LectureHall> = {};
  for (const h of LECTURE_HALLS) {
    let hall = await hallRepo.findOneBy({ code: h.code });
    if (!hall) {
      hall = await hallRepo.save(hallRepo.create(h));
    }
    hallsByCode[h.code] = hall;
  }
  console.log(`✅ Seeded ${LECTURE_HALLS.length} lecture halls (GDA, GDB, GDC)`);

  // 3. Seed Cán bộ Quản lý (Gắn với từng Giảng đường)
  const managersByCode: Record<string, Manager> = {};
  for (const m of MANAGERS) {
    let manager = await managerRepo.findOneBy({ managerCode: m.managerCode });
    const hall = hallsByCode[m.hallCode];
    if (!manager && hall) {
      manager = await managerRepo.save(managerRepo.create({
        managerCode: m.managerCode,
        fullName: m.fullName,
        lectureHallId: hall.id,
        phone: m.phone,
        rfidCardEpc: m.rfidCardEpc,
        status: ManagerStatus.ACTIVE,
      }));
    } else if (manager && m.rfidCardEpc && !manager.rfidCardEpc) {
      manager.rfidCardEpc = m.rfidCardEpc;
      await managerRepo.save(manager);
    }
    if (manager) {
      managersByCode[m.managerCode] = manager;
    }
  }
  console.log(`✅ Seeded ${MANAGERS.length} hall managers (CB001, CB002, CB003)`);

  // 4. Seed Teachers (Do CB001 thêm vào)
  const defaultManager = managersByCode['CB001'];
  for (const t of TEACHERS) {
    const exists = await teacherRepo.findOneBy({ employeeCode: t.employeeCode });
    if (!exists) {
      await teacherRepo.save(teacherRepo.create({
        ...t,
        status: TeacherStatus.ACTIVE,
        embeddingPath: null,
        createdByManagerId: defaultManager ? defaultManager.id : null,
      }));
    }
  }
  console.log(`✅ Seeded ${TEACHERS.length} teachers (added by Manager CB001)`);

  // 5. Seed Equipments (Lưu trữ cố định tại Giảng đường A, do CB001 quản lý)
  const defaultHall = hallsByCode['GDA'];
  for (const e of EQUIPMENTS) {
    const exists = await equipmentRepo.findOneBy({ epc: e.epc });
    if (!exists && defaultHall) {
      await equipmentRepo.save(equipmentRepo.create({
        ...e,
        lectureHallId: defaultHall.id,
        createdByManagerId: defaultManager ? defaultManager.id : null,
        status: EquipmentStatus.AVAILABLE,
        notes: null,
      }));
    }
  }
  console.log(`✅ Seeded ${EQUIPMENTS.length} equipments (assigned to Lecture Hall A)`);

  await ds.destroy();
  console.log('\n🎉 Seed completed successfully!');
}

seed().catch((err) => {
  console.error('❌ Seed failed:', err);
  process.exit(1);
});
