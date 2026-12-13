package org.brained;

import java.io.*;
import java.nio.*;
import java.util.zip.GZIPInputStream;
import org.brained.common.Api.Failure;
import org.springframework.web.multipart.MultipartFile;

record NiftiGeometry(int[] dimensions, double[] voxelSpacing, double[][] affine) {
    static NiftiGeometry read(MultipartFile file) throws IOException {
        String name = file.getOriginalFilename() == null ? "" : file.getOriginalFilename().toLowerCase(java.util.Locale.ROOT);
        if (!name.endsWith(".nii") && !name.endsWith(".nii.gz")) throw format();
        try (var raw = file.getInputStream();
             var data = name.endsWith(".gz") ? new GZIPInputStream(raw) : raw) {
            byte[] prefix = data.readNBytes(4);
            if (prefix.length != 4) throw format();
            var order = ByteOrder.LITTLE_ENDIAN;
            int size = ByteBuffer.wrap(prefix).order(order).getInt();
            if (size != 348 && size != 540) {
                order = ByteOrder.BIG_ENDIAN;
                size = ByteBuffer.wrap(prefix).order(order).getInt();
            }
            boolean v2 = size == 540;
            if (size != 348 && !v2) throw format();
            byte[] rest = data.readNBytes(size - 4);
            if (rest.length != size - 4) throw format();
            var header = ByteBuffer.allocate(size).order(order).put(prefix).put(rest);
            int magic = v2 ? 4 : 344;
            if (header.get(magic) != 'n' || header.get(magic + 1) != '+' ||
                header.get(magic + 2) != (v2 ? '2' : '1') || header.get(magic + 3) != 0) throw format();
            if ((v2 ? header.getLong(16) : header.getShort(40)) != 3) throw geometry();
            int[] shape = new int[3];
            double[] zoom = new double[3];
            long voxels = 1;
            for (int axis = 0; axis < 3; axis++) {
                long dim = v2 ? header.getLong(24 + axis * 8) : header.getShort(42 + axis * 2);
                if (dim < 1 || dim > Integer.MAX_VALUE / voxels) throw geometry();
                shape[axis] = (int) dim;
                voxels *= dim;
                zoom[axis] = number(header, (v2 ? 112 : 80) + axis * (v2 ? 8 : 4), v2);
                if (!Double.isFinite(zoom[axis]) || zoom[axis] <= 0) throw geometry();
            }
            if (((v2 ? header.getInt(500) : header.get(123)) & 7) != 2) throw geometry();
            double[][] affine = transform(header, v2, shape, zoom);
            for (double[] row : affine) for (double value : row) if (!Double.isFinite(value)) throw geometry();
            double determinant = affine[0][0] * (affine[1][1] * affine[2][2] - affine[1][2] * affine[2][1])
                - affine[0][1] * (affine[1][0] * affine[2][2] - affine[1][2] * affine[2][0])
                + affine[0][2] * (affine[1][0] * affine[2][1] - affine[1][1] * affine[2][0]);
            if (!Double.isFinite(determinant) || determinant == 0) throw geometry();
            long offset = v2 ? header.getLong(168) : (long) header.getFloat(108);
            int bits = header.getShort(v2 ? 14 : 72);
            if (offset < size + 4 || bits < 8 || bits > 256 || bits % 8 != 0) throw format();
            data.skipNBytes(offset - size);
            data.skipNBytes(voxels * (bits / 8L));
            return new NiftiGeometry(shape, zoom, affine);
        } catch (EOFException | java.util.zip.ZipException error) {
            throw format();
        }
    }

    private static double number(ByteBuffer bytes, int at, boolean v2) {
        return v2 ? bytes.getDouble(at) : bytes.getFloat(at);
    }

    private static double[][] transform(ByteBuffer bytes, boolean v2, int[] shape, double[] zoom) {
        int step = v2 ? 8 : 4;
        int sform = v2 ? bytes.getInt(348) : bytes.getShort(254);
        int qform = v2 ? bytes.getInt(344) : bytes.getShort(252);
        double[][] m = new double[4][4];
        m[3][3] = 1;
        if (sform > 0) {
            for (int row = 0; row < 3; row++) for (int col = 0; col < 4; col++)
                m[row][col] = number(bytes, (v2 ? 400 : 280) + (row * 4 + col) * step, v2);
        } else if (qform > 0) {
            int q = v2 ? 352 : 256;
            double b = number(bytes, q, v2), c = number(bytes, q + step, v2), d = number(bytes, q + 2 * step, v2);
            double square = 1 - b*b - c*c - d*d;
            if (square < -1e-6) throw geometry();
            double a = Math.sqrt(Math.max(0, square));
            double[][] rotation = {
                {a*a+b*b-c*c-d*d, 2*(b*c-a*d), 2*(b*d+a*c)},
                {2*(b*c+a*d), a*a+c*c-b*b-d*d, 2*(c*d-a*b)},
                {2*(b*d-a*c), 2*(c*d+a*b), a*a+d*d-b*b-c*c}
            };
            double sign = number(bytes, v2 ? 104 : 76, v2) < 0 ? -1 : 1;
            for (int row = 0; row < 3; row++) {
                for (int col = 0; col < 3; col++) m[row][col] = rotation[row][col] * zoom[col] * (col == 2 ? sign : 1);
                m[row][3] = number(bytes, q + (3 + row) * step, v2);
            }
        } else {
            for (int axis = 0; axis < 3; axis++) {
                m[axis][axis] = zoom[axis] * (axis == 0 ? -1 : 1);
                m[axis][3] = -(shape[axis] - 1) * m[axis][axis] / 2;
            }
        }
        return m;
    }

    void requireSameGrid(NiftiGeometry other) {
        if (!java.util.Arrays.equals(dimensions, other.dimensions)) throw mismatch();
        for (int row = 0; row < 4; row++) for (int col = 0; col < 4; col++)
            if (Math.abs(affine[row][col] - other.affine[row][col]) > 1e-4) throw mismatch();
    }

    private static Failure format() { return new Failure(415, "UNSUPPORTED_FORMAT", "Supply a readable single-file NIfTI."); }
    private static Failure geometry() { return new Failure(422, "INVALID_GEOMETRY", "Supply a valid 3D millimetre NIfTI grid."); }
    private static Failure mismatch() { return new Failure(422, "GEOMETRY_MISMATCH", "Sequence shapes and affines must match."); }
}
