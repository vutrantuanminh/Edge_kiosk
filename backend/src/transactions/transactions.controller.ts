import { Controller, Get, Post, Delete, Param, Body, Query, BadRequestException } from '@nestjs/common';
import { TransactionsService } from './transactions.service.js';
import { Transaction } from './transaction.entity.js';
import { BorrowDto } from './dto/borrow.dto.js';
import { ReturnDto } from './dto/return.dto.js';

@Controller('transactions')
export class TransactionsController {
  constructor(private readonly transactionsService: TransactionsService) {}

  @Get()
  findAll(@Query('limit') limit?: string): Promise<Transaction[]> {
    if (limit === undefined) return this.transactionsService.findAll();
    const count = Number(limit);
    if (!Number.isInteger(count) || count < 1 || count > 1000) {
      throw new BadRequestException('limit phải là số nguyên từ 1 đến 1000.');
    }
    return this.transactionsService.findAll(count);
  }

  /** Lấy tất cả các lượt mượn đang ACTIVE (dùng cho Kiosk đồng bộ cache offline) */
  @Get('active')
  findAllActive(): Promise<Transaction[]> {
    return this.transactionsService.findAllActive();
  }

  /** Lấy transaction đang ACTIVE của giáo viên — phải khai báo TRƯỚC @Get(':id') */
  @Get('active/teacher/:teacherId')
  findActiveByTeacher(@Param('teacherId') teacherId: string): Promise<Transaction | null> {
    return this.transactionsService.findActiveByTeacher(teacherId);
  }

  @Get(':id')
  findOne(@Param('id') id: string): Promise<Transaction> {
    return this.transactionsService.findById(id);
  }

  /** Kiosk gọi sau khi giáo viên xác nhận danh sách thiết bị mượn */
  @Post('borrow')
  borrow(@Body() dto: BorrowDto): Promise<Transaction> {
    return this.transactionsService.createBorrow(
      dto.teacherId,
      dto.equipmentIds,
      dto.lectureHallId,
      dto.clientTxId,
      dto.occurredAt,
    );
  }

  /** Kiosk gọi sau khi giáo viên quét xong toàn bộ thiết bị trả */
  @Post('return')
  processReturn(@Body() dto: ReturnDto): Promise<Transaction> {
    return this.transactionsService.processReturn(
      dto.teacherId,
      dto.scannedEpcList,
      dto.clientTxId,
      dto.occurredAt,
      dto.incidents,
      dto.lectureHallId,
      dto.borrowRef,
    );
  }

  @Delete(':id/cancel')
  cancel(@Param('id') id: string): Promise<Transaction> {
    return this.transactionsService.cancel(id);
  }
}
