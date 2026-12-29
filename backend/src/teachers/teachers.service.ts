import { Injectable, NotFoundException, ConflictException, BadRequestException, Logger } from '@nestjs/common';
import { InjectRepository } from '@nestjs/typeorm';
import { Repository } from 'typeorm';
import * as fs from 'fs';
import * as path from 'path';
import * as os from 'os';
import * as crypto from 'crypto';
import { execFile } from 'child_process';
import { promisify } from 'util';
import { Teacher, TeacherRole, TeacherStatus } from './teacher.entity.js';
import { CreateTeacherDto } from './dto/create-teacher.dto.js';
import { UpdateTeacherDto } from './dto/update-teacher.dto.js';
import { QueryTeacherDto } from './dto/query-teacher.dto.js';
import { EnrollTeacherWebDto } from './dto/enroll-teacher-web.dto.js';
import { Transaction, TransactionStatus } from '../transactions/transaction.entity.js';

const execFileAsync = promisify(execFile);

export interface DeleteTeacherResult {
  success: boolean;
  action: 'deleted' | 'deactivated';
  message: string;
  teacher?: Teacher;
  deletedId?: string;
}

export interface TeacherStatsResult {
  teacher: Teacher;
  totalTransactions: number;
  activeTransactions: number;
}

@Injectable()
export class TeachersService {
  private readonly logger = new Logger(TeachersService.name);

  constructor(
    @InjectRepository(Teacher)
    private readonly teacherRepo: Repository<Teacher>,
    @InjectRepository(Transaction)
    private readonly transactionRepo: Repository<Transaction>,
  ) {}

  /**
   * Lấy danh sách giáo viên với bộ lọc tìm kiếm & trạng thái
   */
  async findAll(query?: QueryTeacherDto): Promise<Teacher[]> {
    const qb = this.teacherRepo
      .createQueryBuilder('teacher')
      .leftJoinAndSelect('teacher.createdByManager', 'createdByManager')
      .leftJoinAndSelect(
        'teacher.transactions',
        'transactions',
        'transactions.status = :txStatus',
        { txStatus: TransactionStatus.ACTIVE },
      )
      .leftJoinAndSelect('transactions.items', 'items')
      .leftJoinAndSelect('items.equipment', 'equipment');

    if (query?.status && query.status !== 'all') {
      qb.andWhere('teacher.status = :status', { status: query.status });
    }

    if (query?.role) {
      qb.andWhere('teacher.role = :role', { role: query.role });
    }

    if (query?.search && query.search.trim().length > 0) {
      const term = `%${query.search.trim().toLowerCase()}%`;
      qb.andWhere(
        '(LOWER(teacher.name) LIKE :term OR LOWER(teacher.employeeCode) LIKE :term)',
        { term },
      );
    }

    qb.orderBy('teacher.employeeCode', 'ASC');
    return qb.getMany();
  }

  /**
   * Tìm giáo viên theo UUID
   */
  async findById(id: string): Promise<Teacher> {
    const teacher = await this.teacherRepo.findOne({
      where: { id },
      relations: { createdByManager: true },
    });
    if (!teacher) {
      throw new NotFoundException(`Không tìm thấy giáo viên với ID: ${id}`);
    }
    return teacher;
  }

  /**
   * Tìm giáo viên theo mã nhân viên (không phân biệt hoa thường)
   */
  async findByEmployeeCode(code: string): Promise<Teacher> {
    const normalizedCode = code.trim().toLowerCase();
    const teacher = await this.teacherRepo
      .createQueryBuilder('teacher')
      .leftJoinAndSelect('teacher.createdByManager', 'createdByManager')
      .where('LOWER(teacher.employeeCode) = :code', { code: normalizedCode })
      .getOne();

    if (!teacher) {
      throw new NotFoundException(`Không tìm thấy giáo viên với mã: ${code}`);
    }
    return teacher;
  }

  /**
   * Thêm mới giáo viên vào cơ sở dữ liệu
   */
  async create(dto: CreateTeacherDto): Promise<Teacher> {
    const code = dto.employeeCode.trim().toUpperCase();

    // Kiểm tra trùng mã nhân viên
    const exists = await this.teacherRepo
      .createQueryBuilder('teacher')
      .where('LOWER(teacher.employeeCode) = LOWER(:code)', { code })
      .getOne();

    if (exists) {
      throw new ConflictException(`Mã giáo viên "${code}" đã tồn tại trong hệ thống (Tên: ${exists.name})`);
    }

    const teacher = this.teacherRepo.create({
      ...dto,
      employeeCode: code,
      name: dto.name.trim(),
    });

    return this.teacherRepo.save(teacher);
  }

  /**
   * Cập nhật thông tin chi tiết giáo viên
   */
  async update(id: string, dto: UpdateTeacherDto): Promise<Teacher> {
    const teacher = await this.findById(id);

    // Kiểm tra nếu đổi mã nhân viên thì không được trùng với giáo viên khác
    if (dto.employeeCode) {
      const newCode = dto.employeeCode.trim().toUpperCase();
      if (newCode.toLowerCase() !== teacher.employeeCode.toLowerCase()) {
        const duplicate = await this.teacherRepo
          .createQueryBuilder('teacher')
          .where('LOWER(teacher.employeeCode) = LOWER(:code)', { code: newCode })
          .andWhere('teacher.id != :id', { id })
          .getOne();

        if (duplicate) {
          throw new ConflictException(`Mã giáo viên "${newCode}" đã được sử dụng bởi ${duplicate.name}`);
        }
        teacher.employeeCode = newCode;
      }
    }

    if (dto.name !== undefined) {
      teacher.name = dto.name.trim();
    }

    if (dto.department !== undefined) {
      teacher.department = dto.department;
    }

    if (dto.createdByManagerId !== undefined) {
      teacher.createdByManagerId = dto.createdByManagerId;
    }

    if (dto.role !== undefined) {
      teacher.role = dto.role;
    }

    if (dto.status === TeacherStatus.INACTIVE) await this.checkCanDeactivate(id);
    if (dto.status !== undefined) {
      teacher.status = dto.status;
    }

    if (dto.embeddingPath !== undefined) {
      teacher.embeddingPath = dto.embeddingPath;
    }

    teacher.updatedAt = new Date();
    return this.teacherRepo.save(teacher);
  }

  /**
   * Cập nhật đường dẫn Face Embedding (gọi sau khi enroll khuôn mặt)
   */
  async updateEmbeddingPath(id: string, embeddingPath: string): Promise<Teacher> {
    const teacher = await this.findById(id);
    teacher.embeddingPath = embeddingPath;
    teacher.updatedAt = new Date();
    return this.teacherRepo.save(teacher);
  }

  /**
   * Đổi trạng thái giáo viên (active / inactive)
   */
  async setStatus(id: string, status: TeacherStatus): Promise<Teacher> {
    const teacher = await this.findById(id);
    if (status === TeacherStatus.INACTIVE) await this.checkCanDeactivate(id);
    teacher.status = status;
    teacher.updatedAt = new Date();
    return this.teacherRepo.save(teacher);
  }

  private async checkCanDeactivate(id: string): Promise<void> {
    if (await this.transactionRepo.count({
      where: { teacherId: id, status: TransactionStatus.ACTIVE },
    })) {
      throw new BadRequestException('Cần hoàn trả hoặc hủy phiếu mượn trước khi khóa tài khoản.');
    }
  }

  /**
   * Xóa giáo viên trực tiếp khỏi cơ sở dữ liệu
   */
  async remove(id: string): Promise<DeleteTeacherResult> {
    const teacher = await this.findById(id);

    const activeCount = await this.transactionRepo.count({
      where: { teacherId: id, status: TransactionStatus.ACTIVE },
    });
    if (activeCount > 0) {
      throw new BadRequestException(
        `Không thể xóa giảng viên "${teacher.name}" (${teacher.employeeCode}) vì đang có lượt mượn thiết bị chưa hoàn trả. Hãy hoàn trả hoặc hủy phiếu mượn trước.`,
      );
    }

    if (await this.transactionRepo.count({ where: { teacherId: id } })) {
      const inactive = await this.setStatus(id, TeacherStatus.INACTIVE);
      return {
        success: true,
        action: 'deactivated',
        message: 'Đã khóa tài khoản và giữ lại lịch sử giao dịch.',
        teacher: inactive,
      };
    }

    const employeeCode = teacher.employeeCode;

    await this.teacherRepo.remove(teacher);

    // Dọn sạch file vector khuôn mặt và cập nhật cache FaceEngine
    await this.cleanupTeacherFiles(employeeCode);

    return {
      success: true,
      action: 'deleted',
      message: `Đã xóa giáo viên "${teacher.name}" (${employeeCode}) khỏi cơ sở dữ liệu và xóa dữ liệu khuôn mặt AI.`,
      deletedId: id,
    };
  }

  /**
   * Dọn dẹp file vector và ảnh khuôn mặt khi giáo viên bị xóa
   */
  private async cleanupTeacherFiles(employeeCode: string): Promise<void> {
    const code = employeeCode.trim().toUpperCase();

    // Gọi script gỡ bỏ vector khỏi teachers_db.npz và dọn các file .npy, .jpg
    try {
      const pythonBin = this.getPythonBin();
      const scriptCandidates = [
        path.resolve(process.cwd(), '../kiosk/ai/remove_teacher_embedding.py'),
        path.resolve(process.cwd(), 'kiosk/ai/remove_teacher_embedding.py'),
        '/home/oc/Downloads/datn/kiosk/ai/remove_teacher_embedding.py',
      ];
      let removeScript = '';
      for (const s of scriptCandidates) {
        if (fs.existsSync(s)) {
          removeScript = s;
          break;
        }
      }

      if (removeScript) {
        await execFileAsync(pythonBin, [removeScript, '--code', code], { timeout: 15000 });
        this.logger.log(`Đã gỡ bỏ dữ liệu khuôn mặt của giáo viên [${code}] khỏi FaceEngine.`);
      }
    } catch (err: any) {
      this.logger.warn(`Lỗi khi gọi remove_teacher_embedding.py cho [${code}]: ${err.message}`);
    }
  }

  /**
   * Thống kê giao dịch của giáo viên
   */
  async getTeacherStats(id: string): Promise<TeacherStatsResult> {
    const teacher = await this.findById(id);
    const totalTransactions = await this.transactionRepo.count({
      where: { teacherId: id },
    });
    const activeTransactions = await this.transactionRepo.count({
      where: { teacherId: id, status: TransactionStatus.ACTIVE },
    });

    return {
      teacher,
      totalTransactions,
      activeTransactions,
    };
  }

  getFaceDbPath(): string {
    const candidates = [
      path.resolve(process.cwd(), '../kiosk/data/teachers/teachers_db.npz'),
      path.resolve(process.cwd(), 'kiosk/data/teachers/teachers_db.npz'),
      '/home/oc/Downloads/datn/kiosk/data/teachers/teachers_db.npz',
    ];
    for (const c of candidates) {
      if (fs.existsSync(c)) return c;
    }
    return candidates[0];
  }

  getFaceDbInfo(): { exists: boolean; mtime: number; size: number } {
    const dbPath = this.getFaceDbPath();
    if (fs.existsSync(dbPath)) {
      const stat = fs.statSync(dbPath);
      return { exists: true, mtime: stat.mtimeMs, size: stat.size };
    }
    return { exists: false, mtime: 0, size: 0 };
  }

  private getPythonBin(): string {
    const candidates = [
      '/home/oc/Desktop/test/venv/bin/python',
      path.resolve(process.cwd(), '../venv/bin/python'),
      path.resolve(process.cwd(), '../.venv/bin/python'),
      path.resolve(process.cwd(), 'venv/bin/python'),
      'python3',
    ];
    for (const c of candidates) {
      if (fs.existsSync(c)) return c;
    }
    return 'python3';
  }

  private getEnrollScriptPath(): string {
    const candidates = [
      path.resolve(process.cwd(), '../kiosk/ai/enroll_from_image.py'),
      path.resolve(process.cwd(), 'kiosk/ai/enroll_from_image.py'),
      '/home/oc/Downloads/datn/kiosk/ai/enroll_from_image.py',
    ];
    for (const c of candidates) {
      if (fs.existsSync(c)) return c;
    }
    throw new BadRequestException('Không tìm thấy kịch bản AI kiosk/ai/enroll_from_image.py.');
  }

  /**
   * Đăng ký giảng viên trực tiếp từ Web Admin kèm theo ảnh chụp webcam.
   * Xử lý: Kiểm tra trùng mã -> Trích xuất vector 128D -> Chống trùng lặp khuôn mặt -> Lưu file .npy/.jpg -> Ghi vào DB
   */
  async enrollWeb(dto: EnrollTeacherWebDto): Promise<Teacher> {
    const code = dto.employeeCode.trim().toUpperCase();
    const name = dto.name.trim();
    if (!/^[A-Z0-9][A-Z0-9_-]*$/.test(code) || !name || /[\\/\0]/.test(name)) {
      throw new BadRequestException('Mã hoặc tên giảng viên chứa ký tự không hợp lệ.');
    }

    // 1. Kiểm tra trùng mã giáo viên trong DB trước
    const exists = await this.teacherRepo
      .createQueryBuilder('teacher')
      .where('LOWER(teacher.employeeCode) = LOWER(:code)', { code })
      .getOne();

    if (exists) {
      throw new ConflictException(`Mã giáo viên "${code}" đã tồn tại trong hệ thống (Tên: ${exists.name})`);
    }

    // 2. Chuyển đổi dữ liệu ảnh Base64
    let base64Data = dto.imageBase64;
    if (base64Data.includes(',')) {
      base64Data = base64Data.split(',')[1];
    }
    const buffer = Buffer.from(base64Data, 'base64');
    if (buffer.length < 500) {
      throw new BadRequestException('Dữ liệu ảnh chụp không hợp lệ hoặc quá nhỏ.');
    }

    const tempFilePath = path.join(
      os.tmpdir(),
      `enroll_${code}_${Date.now()}_${Math.random().toString(36).substring(7)}.jpg`,
    );
    const pythonBin = this.getPythonBin();
    const scriptPath = this.getEnrollScriptPath();
    const teacherId = crypto.randomUUID();
    await fs.promises.writeFile(tempFilePath, buffer, { mode: 0o600, flag: "wx" });

    try {
      const { stdout, stderr } = await execFileAsync(
        pythonBin,
        [scriptPath, '--code', code, '--name', name, '--image', tempFilePath, '--id', teacherId],
        { timeout: 30000, maxBuffer: 10 * 1024 * 1024 },
      );

      let result: { success: boolean; embeddingPath?: string; error?: string };
      try {
        result = JSON.parse(stdout.trim());
      } catch {
        throw new BadRequestException(
          stderr || stdout || 'Lỗi không xác định từ tiến trình trích xuất đặc trưng AI.',
        );
      }

      if (!result.success || !result.embeddingPath) {
        throw new BadRequestException(result.error || 'Trích xuất khuôn mặt thất bại.');
      }

      // 3. Tạo và lưu giáo viên vào cơ sở dữ liệu với UUID đồng bộ tuyệt đối
      const teacher = this.teacherRepo.create({
        id: teacherId,
        employeeCode: code,
        name,
        department: dto.department?.trim() || null,
        role: dto.role || TeacherRole.TEACHER,
        status: TeacherStatus.ACTIVE,
        embeddingPath: result.embeddingPath,
      });

      return await this.teacherRepo.save(teacher);
    } catch (error: any) {
      if (error instanceof ConflictException || error instanceof BadRequestException) {
        throw error;
      }
      if (error.stdout) {
        let parsed: any = null;
        try {
          parsed = JSON.parse(error.stdout.trim());
        } catch {
          // ignore
        }
        if (parsed && parsed.error) {
          throw new BadRequestException(parsed.error);
        }
      }
      if (error.stderr && error.stderr.trim().length > 0) {
        throw new BadRequestException(`Lỗi tiến trình AI: ${error.stderr.trim()}`);
      }
      throw new BadRequestException(error.message || 'Lỗi khi xử lý nhận diện khuôn mặt.');
    } finally {
      // Dọn dẹp file tạm
      fs.promises.unlink(tempFilePath).catch(() => {});
    }
  }

  /**
   * Lấy đường dẫn file ảnh chân dung của giáo viên
   */
  async getPhotoPath(id: string): Promise<string> {
    const teacher = await this.findById(id);
    if (!teacher.embeddingPath) {
      throw new NotFoundException('Giáo viên này chưa có dữ liệu khuôn mặt.');
    }
    const photoPath = path.resolve(teacher.embeddingPath.replace(/\.npy$/, '.jpg'));
    const directory = path.dirname(this.getFaceDbPath());
    if (path.dirname(photoPath) !== directory || !photoPath.endsWith('.jpg') ||
        !fs.existsSync(photoPath) || !fs.lstatSync(photoPath).isFile()) {
      throw new NotFoundException('Không tìm thấy file ảnh chân dung trên máy chủ.');
    }
    return photoPath;
  }
}
