import { NestFactory } from '@nestjs/core';
import { Logger, ValidationPipe } from '@nestjs/common';
import { json, urlencoded, type NextFunction, type Request, type Response } from 'express';
import { AppModule } from './app.module.js';

async function bootstrap() {
  const app = await NestFactory.create(AppModule);

  // Tăng giới hạn payload body để hỗ trợ gửi ảnh Base64 từ Web Admin
  app.use(json({ limit: '25mb' }));
  app.use(urlencoded({ extended: true, limit: '25mb' }));

  // Prefix toàn bộ API với /api
  app.setGlobalPrefix('api');

  // Validate request body tự động dựa trên DTO decorators
  app.useGlobalPipes(
    new ValidationPipe({
      whitelist: true,       // loại bỏ các field không có trong DTO
      forbidNonWhitelisted: true, // trả lỗi nếu client gửi field lạ
      transform: true,       // tự convert kiểu dữ liệu (string -> number, ...)
    }),
  );

  // Bảo vệ API bằng X-Kiosk-Key khi cấu hình KIOSK_API_KEY trong .env
  const kioskApiKey = process.env.KIOSK_API_KEY?.trim();
  if (kioskApiKey) {
    app.use('/api', (req: Request, res: Response, next: NextFunction) => {
      if (req.method === 'OPTIONS' || req.path === '/health') {
        return next();
      }
      const headerKey =
        (req.headers['x-kiosk-key'] as string | undefined)?.trim() ||
        (req.headers.authorization?.startsWith('Bearer ')
          ? req.headers.authorization.slice(7).trim()
          : '');
      if (headerKey !== kioskApiKey) {
        return res.status(401).json({
          statusCode: 401,
          message: 'Thiếu hoặc sai X-Kiosk-Key',
        });
      }
      return next();
    });
  } else {
    Logger.warn('KIOSK_API_KEY chưa được cấu hình — API đang mở không cần khóa xác thực.', 'Bootstrap');
  }

  // Cho phép Web Admin gọi API (hỗ trợ danh sách origin phân tách bằng dấu phẩy)
  const rawCors = process.env.CORS_ORIGIN?.trim();
  const corsOrigin = rawCors
    ? rawCors === '*'
      ? '*'
      : rawCors.split(',').map((o) => o.trim()).filter(Boolean)
    : process.env.NODE_ENV === 'production'
      ? false
      : '*';

  app.enableCors({
    origin: corsOrigin,
    methods: ['GET', 'POST', 'PATCH', 'DELETE'],
    allowedHeaders: ['Content-Type', 'Authorization', 'X-Kiosk-Key'],
  });

  const port = process.env.PORT ?? 3002;
  await app.listen(port, process.env.HOST || '0.0.0.0');
  Logger.log(`Backend is running on ${await app.getUrl()}/api`, 'Bootstrap');
}

await bootstrap();
