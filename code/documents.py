from pathlib import Path


def pdf(number, order, total):
    lines = ['North Market   /   Accounts payable', 'SUPPLIER INVOICE', 'Supplier: Polar Foods',
             'Vendor ID: V101', 'Invoice ID: '+number, 'Currency: BRL']
    if order:
        lines.append('Purchase order: '+order)
    lines += ['Refrigeration service   |   1 unit', 'Total due: '+total,
              'Training document only - no payment due']
    stream = ''.join(f'BT /F1 {24 if i == 1 else 16} Tf 60 {740-i*56} Td ({s}) Tj ET\n'
                     for i, s in enumerate(lines)).encode()
    objects = [b'<< /Type /Catalog /Pages 2 0 R >>',
               b'<< /Type /Pages /Kids [3 0 R] /Count 1 >>',
               b'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>',
               b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>',
               b'<< /Length %d >>\nstream\n'%len(stream)+stream+b'endstream']
    data = b'%PDF-1.4\n'
    offsets = [b'0000000000 65535 f \n']
    for i, obj in enumerate(objects, 1):
        offsets.append(b'%010d 00000 n \n'%len(data))
        data += b'%d 0 obj\n'%i+obj+b'\nendobj\n'
    return data+b'xref\n0 6\n'+b''.join(offsets)+b'trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n'%len(data)


if __name__ == '__main__':
    for i, (order, total) in enumerate([('PO-101','4580.00'),('PO-102','4850.00'),('','4580.00')],1):
        Path(f'{i}.pdf').write_bytes(pdf(f'INV-10{i}',order,total))
