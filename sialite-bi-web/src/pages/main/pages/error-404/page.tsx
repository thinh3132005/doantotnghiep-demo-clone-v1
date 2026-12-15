import { PageMeta } from "@/components/shared/page-meta";
import Error404 from "./index";

export default function Error404Page() {
  return (
    <div>
      <PageMeta
        title="Không tìm thấy trang | MartVi Insight"
        description="Trang bạn tìm không tồn tại hoặc đã được chuyển."
      />
      <Error404 />
    </div>
  );
}
