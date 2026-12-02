import { Controller, Get, Post, Patch, Delete, Param, Body } from '@nestjs/common';
import { LectureHallsService } from './lecture-halls.service.js';
import { LectureHall } from './lecture-hall.entity.js';
import { CreateLectureHallDto } from './dto/create-lecture-hall.dto.js';
import { UpdateLectureHallDto } from './dto/update-lecture-hall.dto.js';

@Controller('lecture-halls')
export class LectureHallsController {
  constructor(private readonly lectureHallsService: LectureHallsService) {}

  @Get()
  findAll(): Promise<LectureHall[]> {
    return this.lectureHallsService.findAll();
  }

  @Get('code/:code')
  findByCode(@Param('code') code: string): Promise<LectureHall> {
    return this.lectureHallsService.findByCode(code);
  }

  @Get(':id')
  findOne(@Param('id') id: string): Promise<LectureHall> {
    return this.lectureHallsService.findById(id);
  }

  @Post()
  create(@Body() dto: CreateLectureHallDto): Promise<LectureHall> {
    return this.lectureHallsService.create(dto);
  }

  @Patch(':id')
  update(@Param('id') id: string, @Body() dto: UpdateLectureHallDto): Promise<LectureHall> {
    return this.lectureHallsService.update(id, dto);
  }

  @Delete(':id')
  async remove(@Param('id') id: string): Promise<{ success: boolean; message: string }> {
    await this.lectureHallsService.remove(id);
    return { success: true, message: `Giảng đường ${id} đã được xóa` };
  }
}

