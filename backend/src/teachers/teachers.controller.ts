import {
  Controller,
  Get,
  Post,
  Patch,
  Put,
  Delete,
  Param,
  Body,
  Query,
  Res,
  NotFoundException,
} from '@nestjs/common';
import type { Response } from 'express';
import * as fs from 'fs';
import { TeachersService, DeleteTeacherResult, TeacherStatsResult } from './teachers.service.js';
import { Teacher } from './teacher.entity.js';
import { CreateTeacherDto } from './dto/create-teacher.dto.js';
import { EnrollTeacherWebDto } from './dto/enroll-teacher-web.dto.js';
import {
  UpdateTeacherDto,
  UpdateTeacherStatusDto,
  UpdateEmbeddingPathDto,
} from './dto/update-teacher.dto.js';
import { QueryTeacherDto } from './dto/query-teacher.dto.js';

@Controller('teachers')
export class TeachersController {
  constructor(private readonly teachersService: TeachersService) {}

  /**
   * Lấy danh sách giáo viên: hỗ trợ tìm kiếm theo tên/mã, lọc theo trạng thái và vai trò
   * Ví dụ: /api/teachers?search=An&status=active&role=teacher
   */
  @Get()
  findAll(@Query() query: QueryTeacherDto): Promise<Teacher[]> {
    return this.teachersService.findAll(query);
  }

  /**
   * Tra cứu giáo viên theo Mã số nhân viên (ví dụ: GV001)
   */
  @Get('code/:code')
  findByCode(@Param('code') code: string): Promise<Teacher> {
    return this.teachersService.findByEmployeeCode(code);
  }

  /**
   * Lấy thống kê số lượng giao dịch của giáo viên
   */
  @Get(':id/stats')
  getStats(@Param('id') id: string): Promise<TeacherStatsResult> {
    return this.teachersService.getTeacherStats(id);
  }

  /**
   * Lấy thông tin chi tiết giáo viên theo UUID
   */
  @Get(':id')
  findOne(@Param('id') id: string): Promise<Teacher> {
    return this.teachersService.findById(id);
  }

  /**
   * Thêm mới một giáo viên vào hệ thống
   */
  @Post()
  create(@Body() dto: CreateTeacherDto): Promise<Teacher> {
    return this.teachersService.create(dto);
  }

  /**
   * Đăng ký giảng viên mới từ Web Admin kèm theo ảnh chụp khuôn mặt
   * (Nhận diện mặt -> Kiểm tra trùng lặp -> Trích xuất 128D -> Lưu DB)
   */
  @Post('enroll-web')
  enrollWeb(@Body() dto: EnrollTeacherWebDto): Promise<Teacher> {
    return this.teachersService.enrollWeb(dto);
  }

  /**
   * Thông tin cơ sở dữ liệu khuôn mặt tập trung (dành cho Kiosk auto-sync)
   */
  @Get('face-db/info')
  getFaceDbInfo(): { exists: boolean; mtime: number; size: number } {
    return this.teachersService.getFaceDbInfo();
  }

  /**
   * Tải file cơ sở dữ liệu khuôn mặt tập trung teachers_db.npz về Kiosk
   */
  @Get('face-db/download')
  downloadFaceDb(@Res() res: Response): void {
    const dbPath = this.teachersService.getFaceDbPath();
    if (!fs.existsSync(dbPath)) {
      throw new NotFoundException('Chưa có cơ sở dữ liệu khuôn mặt teachers_db.npz');
    }
    res.download(dbPath, 'teachers_db.npz');
  }

  /**
   * Xem ảnh chân dung của giáo viên
   */
  @Get(':id/photo')
  async getPhoto(@Param('id') id: string, @Res() res: Response): Promise<void> {
    const photoPath = await this.teachersService.getPhotoPath(id);
    res.sendFile(photoPath);
  }

  /**
   * Cập nhật thông tin chi tiết của giáo viên (tên, mã, vai trò, trạng thái, embedding)
   */
  @Patch(':id')
  update(
    @Param('id') id: string,
    @Body() dto: UpdateTeacherDto,
  ): Promise<Teacher> {
    return this.teachersService.update(id, dto);
  }

  /**
   * Hỗ trợ cập nhật đầy đủ (PUT)
   */
  @Put(':id')
  fullUpdate(
    @Param('id') id: string,
    @Body() dto: UpdateTeacherDto,
  ): Promise<Teacher> {
    return this.teachersService.update(id, dto);
  }

  /**
   * Gọi sau khi enroll khuôn mặt thành công trên kiosk
   */
  @Patch(':id/embedding')
  updateEmbedding(
    @Param('id') id: string,
    @Body() dto: UpdateEmbeddingPathDto,
  ): Promise<Teacher> {
    return this.teachersService.updateEmbeddingPath(id, dto.embeddingPath);
  }

  /**
   * Đổi trạng thái kích hoạt / vô hiệu hóa giáo viên
   */
  @Patch(':id/status')
  setStatus(
    @Param('id') id: string,
    @Body() dto: UpdateTeacherStatusDto,
  ): Promise<Teacher> {
    return this.teachersService.setStatus(id, dto.status);
  }

  /**
   * Xóa giáo viên khỏi hệ thống
   */
  @Delete(':id')
  remove(@Param('id') id: string): Promise<DeleteTeacherResult> {
    return this.teachersService.remove(id);
  }
}
