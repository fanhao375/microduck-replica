import 'package:flutter_test/flutter_test.dart';
import 'package:fanduck/robot/ble_link.dart';

// 广播格式照 control.62 duck-ble/src/adv.rs：公司 ID 0xFFFF，4 字节 IPv4，后面可选 1 个标记字节
void main() {
  test('带公司 ID 前缀、只有地址（老固件 / 新驱动空闲）', () {
    final a = BleAdvert.parse([0xFF, 0xFF, 192, 168, 1, 23])!;
    expect(a.ip, '192.168.1.23');
    expect(a.busy, isFalse);
  });

  test('正连着别的手机：地址后面跟 0x02', () {
    final a = BleAdvert.parse([0xFF, 0xFF, 192, 168, 1, 23, 0x02])!;
    expect(a.busy, isTrue);
    expect(a.ip, '192.168.1.23');
  });

  test('扩展广播副本 0x01 不算忙', () {
    expect(BleAdvert.parse([0xFF, 0xFF, 10, 0, 0, 5, 0x01])!.busy, isFalse);
  });

  test('还没连 WiFi：0.0.0.0 记成没有 IP', () {
    final a = BleAdvert.parse([0xFF, 0xFF, 0, 0, 0, 0])!;
    expect(a.ip, isNull);
  });

  test('插件去掉了公司 ID 前缀时也认', () {
    final a = BleAdvert.parse([10, 42, 0, 1, 0x02])!;
    expect(a.ip, '10.42.0.1');
    expect(a.busy, isTrue);
  });

  test('认不出来的数据返回 null', () {
    expect(BleAdvert.parse([]), isNull);
    expect(BleAdvert.parse([1, 2, 3]), isNull);
    expect(BleAdvert.parse([0xFF, 0xFF, 1, 2, 3, 4, 5, 6]), isNull);
  });
}
