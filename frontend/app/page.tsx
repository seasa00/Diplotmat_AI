import { GenerateMessage } from "@/features/generate-message/generate-message";

export default function Home() {
  return (
    <main className="page-shell">
      <header className="site-header"><a className="wordmark" href="#top" aria-label="diplomat home">diplomat<span>.</span></a><p>Made for office survivors.</p></header>
      <div id="top"><GenerateMessage /></div>
      <footer className="site-footer">
        <p className="footer-line">สร้างขึ้นเพื่อคนที่ต้องพิมพ์ว่า “รับทราบครับ”<br />ทั้งที่ไม่อยากรับทราบ</p>
        <p className="privacy-note">ข้อความจะถูกประมวลผลโดยผู้ให้บริการ AI ภายนอก โปรดอย่าใส่ข้อมูลลับของที่ทำงาน<br className="desktop-break" /> ร่างทุกฉบับมีไว้ให้คุณตรวจสอบ และจะไม่มีการส่งข้อความแทนคุณ</p>
      </footer>
    </main>
  );
}
