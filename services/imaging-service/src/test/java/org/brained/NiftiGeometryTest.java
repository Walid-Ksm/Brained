package org.brained;

import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import org.brained.common.Api;
import org.junit.jupiter.api.Test;
import org.springframework.mock.web.MockMultipartFile;
import static org.junit.jupiter.api.Assertions.*;

class NiftiGeometryTest {
    @Test void checkedGeometryMatchesTheImageGrid() throws Exception {
        var first = NiftiGeometry.read(nifti(0));
        assertArrayEquals(new int[]{2, 2, 2}, first.dimensions());
        assertArrayEquals(new double[]{1, 1, 1}, first.voxelSpacing());
        assertEquals(1, first.affine()[0][0]);
        var error = assertThrows(Api.Failure.class, () -> first.requireSameGrid(NiftiGeometry.read(nifti(5))));
        assertEquals("GEOMETRY_MISMATCH", error.code);
    }

    @Test void rejectNonNifti() {
        var file = new MockMultipartFile("T1", "image.dcm", "application/octet-stream", new byte[360]);
        assertEquals("UNSUPPORTED_FORMAT", assertThrows(Api.Failure.class, () -> NiftiGeometry.read(file)).code);
    }

    private MockMultipartFile nifti(float translation) {
        var data = ByteBuffer.allocate(360).order(ByteOrder.LITTLE_ENDIAN);
        data.putInt(0, 348).putShort(40, (short) 3).putShort(42, (short) 2).putShort(44, (short) 2)
            .putShort(46, (short) 2).putShort(70, (short) 2).putShort(72, (short) 8)
            .putFloat(80, 1).putFloat(84, 1).putFloat(88, 1).putFloat(108, 352)
            .put(123, (byte) 2).putShort(254, (short) 1).putFloat(280, 1).putFloat(292, translation)
            .putFloat(300, 1).putFloat(320, 1).put(344, (byte) 'n').put(345, (byte) '+').put(346, (byte) '1');
        return new MockMultipartFile("T1", "brain.nii", "application/octet-stream", data.array());
    }
}
