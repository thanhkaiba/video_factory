/* Khắm Studio (was Neon Idol Studio): the characters who keep the studio company, and the manga-page cover of the overview.
   Loaded after studio.js, before app.js / hub.js. Built-in pictures are official character art from each series'
   Fandom wiki; the owner can add more (still or GIF) from a link on the portal. Credits sit at the bottom of every
   page; this is a personal, non-commercial studio. Only adult characters are built in. */
(() => {
  'use strict';
  const W = '/static/art/waifu/';
  // cut: a render on a transparent background (stands free); otherwise shown inside a slanted frame
  const G = '/static/art/gif/';
  const BUILT = [
    { id: 'raiden', name: 'Raiden Shogun', jp: '雷電将軍', series: 'Genshin Impact', wiki: 'https://genshin-impact.fandom.com/wiki/Raiden_Shogun', cut: true, fx: true, line: 'Vĩnh hằng là… lịch đăng đều đặn.', color: '#8b5cf6', gif: 'raiden2' },
    { id: 'rosaria', name: 'Rosaria', jp: 'ロサリア', series: 'Genshin Impact', wiki: 'https://genshin-impact.fandom.com/wiki/Rosaria', cut: true, fx: true, line: 'Tăng ca à? …Chỉ lần này thôi đấy.', color: '#be123c' },
    { id: 'yae', name: 'Yae Miko', jp: '八重神子', series: 'Genshin Impact', wiki: 'https://genshin-impact.fandom.com/wiki/Yae_Miko', cut: true, fx: true, line: 'Một câu chuyện hay… ta thích lắm đó.', color: '#ec4899', gif: 'yae1' },
    { id: 'shenhe', name: 'Shenhe', jp: '申鶴', series: 'Genshin Impact', wiki: 'https://genshin-impact.fandom.com/wiki/Shenhe', cut: true, fx: true, line: 'Ta sẽ trông chừng hàng đợi giúp ngươi.', color: '#60a5fa', gif: 'shenhe1' },
    { id: 'eula', name: 'Eula', jp: 'エウルア', series: 'Genshin Impact', wiki: 'https://genshin-impact.fandom.com/wiki/Eula', cut: true, fx: true, line: 'Mối thù này… ta sẽ ghi nhớ. Làm video đi.', color: '#38bdf8', gif: 'eula1' },
    { id: 'yelan', name: 'Yelan', jp: '夜蘭', series: 'Genshin Impact', wiki: 'https://genshin-impact.fandom.com/wiki/Yelan', cut: true, fx: true, line: 'Thông tin là vũ khí. Kịch bản đâu?', color: '#3b82f6', gif: 'yelan1' },
    { id: 'clorinde', name: 'Clorinde', jp: 'クロリンデ', series: 'Genshin Impact', wiki: 'https://genshin-impact.fandom.com/wiki/Clorinde', cut: true, fx: true, line: 'Một phát, trúng đích. Như tiêu đề hay.', color: '#6366f1', gif: 'clorinde1' },
    { id: 'arlecchino', name: 'Arlecchino', jp: 'アルレッキーノ', series: 'Genshin Impact', wiki: 'https://genshin-impact.fandom.com/wiki/Arlecchino', cut: true, fx: true, line: 'Đúng hạn. Không ngoại lệ.', color: '#dc2626', gif: 'arlecchino1' },
    { id: 'navia', name: 'Navia', jp: 'ナヴィア', series: 'Genshin Impact', wiki: 'https://genshin-impact.fandom.com/wiki/Navia', cut: true, fx: true, line: 'Lên sóng thật lộng lẫy nào!', color: '#eab308', gif: 'navia1' },
    { id: 'dehya', name: 'Dehya', jp: 'ディシア', series: 'Genshin Impact', wiki: 'https://genshin-impact.fandom.com/wiki/Dehya', cut: true, fx: true, line: 'Việc khó cứ để tôi lo.', color: '#ea580c' },
    { id: 'mavuika', name: 'Mavuika', jp: 'マーヴィカ', series: 'Genshin Impact', wiki: 'https://genshin-impact.fandom.com/wiki/Mavuika', cut: true, fx: true, line: 'Đốt cháy bảng xếp hạng nào!', color: '#f97316', gif: 'mavuika1' },
    { id: 'xilonen', name: 'Xilonen', jp: 'シロネン', series: 'Genshin Impact', wiki: 'https://genshin-impact.fandom.com/wiki/Xilonen', cut: true, fx: true, line: 'Rèn xong rồi. Bản dựng đẹp chứ?', color: '#f59e0b' },
    { id: 'jingliu', name: 'Jingliu', jp: '鏡流', series: 'Honkai: Star Rail', wiki: 'https://honkai-star-rail.fandom.com/wiki/Jingliu', cut: true, fx: true, line: 'Trăng lên rồi. Xuất bản thôi.', color: '#60a5fa', gif: 'jingliu1' },
    { id: 'acheron', name: 'Acheron', jp: '黄泉', series: 'Honkai: Star Rail', wiki: 'https://honkai-star-rail.fandom.com/wiki/Acheron', cut: true, wide: true, line: 'Một nhát kiếm, một video hoàn hảo.', color: '#a855f7' },
    { id: 'tifa', name: 'Tifa Lockhart', jp: 'ティファ・ロックハート', series: 'Final Fantasy VII', wiki: 'https://finalfantasy.fandom.com/wiki/Tifa_Lockhart', cut: true, line: 'Sẵn sàng tung cú đấm vào thuật toán chưa?', color: '#c2410c', gif: 'tifa1' },
    { id: '2b', name: '2B', jp: 'ヨルハ二号B型', series: 'NieR:Automata', wiki: 'https://nier.fandom.com/wiki/YoRHa_No.2_Type_B', cut: true, line: 'Nhiệm vụ: xuất bản. Vinh quang cho kênh.', color: '#94a3b8', gif: '2b1' },
    { id: 'lisa', name: 'Lisa Minci', jp: 'リサ', series: 'Genshin Impact', wiki: 'https://genshin-impact.fandom.com/wiki/Lisa', cut: true, fx: true, line: 'Tài liệu đủ rồi, cưng ơi. Viết đi.', color: '#9333ea' },
    { id: 'ningguang', name: 'Ningguang', jp: '凝光', series: 'Genshin Impact', wiki: 'https://genshin-impact.fandom.com/wiki/Ningguang', cut: true, fx: true, line: 'Mỗi lượt xem đều là lợi nhuận.', color: '#ca8a04', gif: 'ningguang1' },
    { id: 'jean', name: 'Jean', jp: 'ジン', series: 'Genshin Impact', wiki: 'https://genshin-impact.fandom.com/wiki/Jean', cut: true, fx: true, line: 'Việc hôm nay không để ngày mai.', color: '#2dd4bf' },
    { id: 'beidou', name: 'Beidou', jp: '北斗', series: 'Genshin Impact', wiki: 'https://genshin-impact.fandom.com/wiki/Beidou', cut: true, fx: true, line: 'Giương buồm! Video này ra khơi!', color: '#b91c1c', gif: 'beidou1' },
    { id: 'candace', name: 'Candace', jp: 'キャンディス', series: 'Genshin Impact', wiki: 'https://genshin-impact.fandom.com/wiki/Candace', cut: true, fx: true, line: 'Ta sẽ canh giữ kênh này.', color: '#0ea5e9' },
    { id: 'jade', name: 'Jade', jp: 'ジェイド', series: 'Honkai: Star Rail', wiki: 'https://honkai-star-rail.fandom.com/wiki/Jade', cut: true, fx: true, line: 'Mọi thứ đều có giá. Kể cả lượt xem.', color: '#a855f7', gif: 'jade1' },
    { id: 'ruanmei', name: 'Ruan Mei', jp: 'ルアン・メェイ', series: 'Honkai: Star Rail', wiki: 'https://honkai-star-rail.fandom.com/wiki/Ruan_Mei', cut: true, fx: true, line: 'Thử nghiệm thêm một tập nữa nhé.', color: '#14b8a6', gif: 'ruanmei1' },
    { id: 'aglaea', name: 'Aglaea', jp: 'アグライア', series: 'Honkai: Star Rail', wiki: 'https://honkai-star-rail.fandom.com/wiki/Aglaea', cut: true, fx: true, line: 'Dệt câu chuyện bằng sợi vàng.', color: '#d4a017' },
    { id: 'yor', name: 'Yor Forger', jp: 'ヨル・フォージャー', series: 'SPY×FAMILY', wiki: 'https://spy-x-family.fandom.com/wiki/Yor_Forger', cut: true, line: 'Hôm nay ta "xử lý" kịch bản nào đây?', color: '#e0354f', gif: 'yor1' },
    { id: 'albedo', name: 'Albedo', jp: 'アルベド', series: 'Overlord', wiki: 'https://overlordmaruyama.fandom.com/wiki/Albedo', cut: true, line: 'Vì Ainz-sama… video này phải hoàn hảo tuyệt đối.', color: '#a78bfa', gif: 'albedo1' },
    { id: 'makima', name: 'Makima', jp: 'マキマ', series: 'Chainsaw Man', wiki: 'https://chainsaw-man.fandom.com/wiki/Makima', cut: true, line: 'Ngoan nào. Bấm Tạo video đi.', color: '#ef4444', gif: 'makima1' },
    { id: 'aerith', name: 'Aerith Gainsborough', jp: 'エアリス', series: 'Final Fantasy VII', wiki: 'https://finalfantasy.fandom.com/wiki/Aerith_Gainsborough', cut: true, line: 'Ý tưởng nở hoa rồi kìa!', color: '#f472b6', gif: 'aerith1' },
    { id: 'mitsuri', name: 'Mitsuri Kanroji', jp: '甘露寺蜜璃', series: 'Demon Slayer', wiki: 'https://kimetsu-no-yaiba.fandom.com/wiki/Mitsuri_Kanroji', cut: true, line: 'Kênh mới hả? Tim mình đập thình thịch luôn!', color: '#f472b6', gif: 'mitsuri1' },
    { id: 'kafka', name: 'Kafka', jp: 'カフカ', series: 'Honkai: Star Rail', wiki: 'https://honkai-star-rail.fandom.com/wiki/Kafka', cut: true, wide: true, line: 'Nghe lời tôi nhé… bấm Tạo video.', color: '#be185d', gif: 'kafka1' },
    { id: 'blackswan', name: 'Black Swan', jp: 'ブラックスワン', series: 'Honkai: Star Rail', wiki: 'https://honkai-star-rail.fandom.com/wiki/Black_Swan', cut: true, wide: true, line: 'Ký ức của khán giả… để tôi giữ giúp.', color: '#7c3aed', gif: 'blackswan1' },
    { id: 'himeko', name: 'Himeko', jp: '姫子', series: 'Honkai: Star Rail', wiki: 'https://honkai-star-rail.fandom.com/wiki/Himeko', cut: true, wide: true, line: 'Cà phê pha rồi. Làm việc thôi!', color: '#dc2626', gif: 'himeko1' },
    { id: 'hancock', name: 'Boa Hancock', jp: 'ボア・ハンコック', series: 'One Piece', wiki: 'https://onepiece.fandom.com/wiki/Boa_Hancock', cut: false, line: 'Video của ta đương nhiên phải triệu view.', color: '#dc2626', gif: 'hancock1' },
    { id: 'robin', name: 'Nico Robin', jp: 'ニコ・ロビン', series: 'One Piece', wiki: 'https://onepiece.fandom.com/wiki/Nico_Robin', cut: false, line: 'Mình đã đọc hết nguồn rồi. Viết thôi.', color: '#6366f1' },
    { id: 'nami', name: 'Nami', jp: 'ナミ', series: 'One Piece', wiki: 'https://onepiece.fandom.com/wiki/Nami', cut: false, line: 'Lượt xem là kho báu. Đi săn thôi!', color: '#fb923c' },
    { id: 'feixiao', name: 'Feixiao', jp: '飛霄', series: 'Honkai: Star Rail', wiki: 'https://honkai-star-rail.fandom.com/wiki/Feixiao', cut: true, wide: true, line: 'Săn view nhanh như gió. Theo kịp không?', color: '#38bdf8', gif: 'feixiao1' },
    { id: 'topaz', name: 'Topaz', jp: 'トパーズ', series: 'Honkai: Star Rail', wiki: 'https://honkai-star-rail.fandom.com/wiki/Topaz_%26_Numby', cut: true, wide: true, line: 'Đầu tư vào video này: lãi chắc.', color: '#ef4444', gif: 'topaz1' },
    { id: 'lingsha', name: 'Lingsha', jp: '霊砂', series: 'Honkai: Star Rail', wiki: 'https://honkai-star-rail.fandom.com/wiki/Lingsha', cut: true, wide: true, line: 'Hương thơm này… là mùi video sắp nổi.', color: '#f97316', gif: 'lingsha1' },
    { id: 'cerydra', name: 'Cerydra', jp: 'ケリュドラ', series: 'Honkai: Star Rail', wiki: 'https://honkai-star-rail.fandom.com/wiki/Cerydra', cut: true, wide: true, line: 'Nước cờ tiếp theo: xuất bản.', color: '#60a5fa' },
    { id: 'hysilens', name: 'Hysilens', jp: 'セイレンス', series: 'Honkai: Star Rail', wiki: 'https://honkai-star-rail.fandom.com/wiki/Hysilens', cut: true, wide: true, line: 'Nghe tiếng sóng không? Khán giả đang tới.', color: '#a78bfa', gif: 'hysilens1' },
    { id: 'serval', name: 'Serval', jp: 'セーバル', series: 'Honkai: Star Rail', wiki: 'https://honkai-star-rail.fandom.com/wiki/Serval', cut: true, wide: true, line: 'Bật loa lên! Tập này phải cháy!', color: '#a855f7', gif: 'serval1' },
    { id: 'natasha', name: 'Natasha', jp: 'ナターシャ', series: 'Honkai: Star Rail', wiki: 'https://honkai-star-rail.fandom.com/wiki/Natasha', cut: true, wide: true, line: 'Video lỗi à? Để chị chữa.', color: '#3b82f6' },
    { id: 'yukong', name: 'Yukong', jp: '御空', series: 'Honkai: Star Rail', wiki: 'https://honkai-star-rail.fandom.com/wiki/Yukong', cut: true, wide: true, line: 'Lịch bay đã định. Cất cánh đúng giờ.', color: '#14b8a6' },
    { id: 'dahlia', name: 'The Dahlia', jp: 'ダリア', series: 'Honkai: Star Rail', wiki: 'https://honkai-star-rail.fandom.com/wiki/The_Dahlia', cut: true, wide: true, line: 'Ký ức đẹp nhất… là tập vừa lên sóng.', color: '#6366f1' },
    { id: 'miyabi', name: 'Hoshimi Miyabi', jp: '星見雅', series: 'Zenless Zone Zero', wiki: 'https://zenless-zone-zero.fandom.com/wiki/Hoshimi_Miyabi', cut: true, line: 'Rút kiếm một lần. Dựng một lần là xong.', color: '#38bdf8', gif: 'miyabi1' },
    { id: 'yanagi', name: 'Tsukishiro Yanagi', jp: '月城柳', series: 'Zenless Zone Zero', wiki: 'https://zenless-zone-zero.fandom.com/wiki/Tsukishiro_Yanagi', cut: true, line: 'Báo cáo đã xong. Mời đạo diễn duyệt.', color: '#f472b6', gif: 'yanagi1' },
    { id: 'evelyn', name: 'Evelyn Chevalier', jp: 'イヴリン', series: 'Zenless Zone Zero', wiki: 'https://zenless-zone-zero.fandom.com/wiki/Evelyn_Chevalier', cut: true, line: 'Lịch trình của ngài, tôi lo hết.', color: '#f59e0b', gif: 'evelyn1' },
    { id: 'astra', name: 'Astra Yao', jp: 'アストラ・ヤオ', series: 'Zenless Zone Zero', wiki: 'https://zenless-zone-zero.fandom.com/wiki/Astra_Yao', cut: true, line: 'Sân khấu sáng đèn rồi. Lên hình thôi!', color: '#22c55e' },
    { id: 'jane', name: 'Jane Doe', jp: 'ジェーン・ドゥ', series: 'Zenless Zone Zero', wiki: 'https://zenless-zone-zero.fandom.com/wiki/Jane_Doe', cut: true, line: 'Bí mật của thuật toán? Hỏi tôi nè.', color: '#ef4444' },
    { id: 'zhuyuan', name: 'Zhu Yuan', jp: '朱鳶', series: 'Zenless Zone Zero', wiki: 'https://zenless-zone-zero.fandom.com/wiki/Zhu_Yuan', cut: true, line: 'Đúng quy trình, đúng giờ, đúng chuẩn.', color: '#3b82f6' },
    { id: 'rina', name: 'Alexandrina Sebastiane', jp: 'リナ', series: 'Zenless Zone Zero', wiki: 'https://zenless-zone-zero.fandom.com/wiki/Alexandrina_Sebastiane', cut: true, line: 'Trà đã pha. Video cũng sắp xong ạ.', color: '#a3a3a3' },
    { id: 'burnice', name: 'Burnice White', jp: 'バーニス', series: 'Zenless Zone Zero', wiki: 'https://zenless-zone-zero.fandom.com/wiki/Burnice_White', cut: true, line: 'Thêm lửa nữa đi! Thumbnail phải rực!', color: '#f97316' },
    { id: 'yixuan', name: 'Yixuan', jp: '儀玄', series: 'Zenless Zone Zero', wiki: 'https://zenless-zone-zero.fandom.com/wiki/Yixuan', cut: true, line: 'Tâm tĩnh thì kịch bản mới sáng.', color: '#eab308' },
    { id: 'caesar', name: 'Caesar King', jp: 'シーザー', series: 'Zenless Zone Zero', wiki: 'https://zenless-zone-zero.fandom.com/wiki/Caesar_King', cut: true, line: 'Chặn hết lỗi lại! Để ta lo!', color: '#84cc16' },
    { id: 'trigger', name: 'Trigger', jp: 'トリガー', series: 'Zenless Zone Zero', wiki: 'https://zenless-zone-zero.fandom.com/wiki/Trigger', cut: true, line: 'Đã ngắm xong. Chờ lệnh đăng.', color: '#facc15' },
    { id: 'yinlin', name: 'Yinlin', jp: '吟霖', series: 'Wuthering Waves', wiki: 'https://wutheringwaves.fandom.com/wiki/Yinlin', cut: true, wide: true, line: 'Giật dây cả bảng xếp hạng, dễ thôi.', color: '#dc2626', gif: 'yinlin1' },
    { id: 'changli', name: 'Changli', jp: '長離', series: 'Wuthering Waves', wiki: 'https://wutheringwaves.fandom.com/wiki/Changli', cut: true, wide: true, line: 'Nước cờ này, ta tính trước mười tập rồi.', color: '#f43f5e', gif: 'changli1' },
    { id: 'camellya', name: 'Camellya', jp: '椿', series: 'Wuthering Waves', wiki: 'https://wutheringwaves.fandom.com/wiki/Camellya', cut: true, wide: true, line: 'Hạt giống đẹp đấy. Cho nó nở thành video đi.', color: '#e11d48' },
    { id: 'carlotta', name: 'Carlotta', jp: 'カルロッタ', series: 'Wuthering Waves', wiki: 'https://wutheringwaves.fandom.com/wiki/Carlotta', cut: true, wide: true, line: 'Một tác phẩm phải thật lộng lẫy.', color: '#f472b6' },
    { id: 'cantarella', name: 'Cantarella', jp: 'カンタレラ', series: 'Wuthering Waves', wiki: 'https://wutheringwaves.fandom.com/wiki/Cantarella', cut: true, wide: true, line: 'Uống một ngụm… rồi xem tập mới nhé.', color: '#6366f1' },
    { id: 'shorekeeper', name: 'Shorekeeper', jp: 'ショアキーパー', series: 'Wuthering Waves', wiki: 'https://wutheringwaves.fandom.com/wiki/Shorekeeper', cut: true, wide: true, line: 'Tôi sẽ canh giữ kênh này cho bạn.', color: '#38bdf8' },
    { id: 'phrolova', name: 'Phrolova', jp: 'フローヴァ', series: 'Wuthering Waves', wiki: 'https://wutheringwaves.fandom.com/wiki/Phrolova', cut: true, wide: true, line: 'Bản nhạc này… hợp với đoạn kết lắm.', color: '#b91c1c' },
    { id: 'augusta', name: 'Augusta', jp: 'オーガスタ', series: 'Wuthering Waves', wiki: 'https://wutheringwaves.fandom.com/wiki/Augusta', cut: true, wide: true, line: 'Vinh quang thuộc về người đăng đều.', color: '#f59e0b' },
    { id: 'chiori', name: 'Chiori', jp: '千織', series: 'Genshin Impact', wiki: 'https://genshin-impact.fandom.com/wiki/Chiori', cut: true, fx: true, line: 'May đo từng khung hình. Đừng cẩu thả.', color: '#d97706' },
    { id: 'emilie', name: 'Emilie', jp: 'エミリエ', series: 'Genshin Impact', wiki: 'https://genshin-impact.fandom.com/wiki/Emilie', cut: true, fx: true, line: 'Mùi hương của một video hay… đây rồi.', color: '#22c55e' },
    { id: 'skirk', name: 'Skirk', jp: 'スカーク', series: 'Genshin Impact', wiki: 'https://genshin-impact.fandom.com/wiki/Skirk', cut: true, fx: true, line: 'Chém gọn. Không thừa một giây.', color: '#818cf8' },
    { id: 'sara', name: 'Kujou Sara', jp: '九条裟羅', series: 'Genshin Impact', wiki: 'https://genshin-impact.fandom.com/wiki/Kujou_Sara', cut: true, fx: true, line: 'Mệnh lệnh đã rõ. Lên lịch ngay.', color: '#7c3aed' },
    { id: 'escoffier', name: 'Escoffier', jp: 'エスコフィエ', series: 'Genshin Impact', wiki: 'https://genshin-impact.fandom.com/wiki/Escoffier', cut: true, fx: true, line: 'Món này phải trình bày cho đẹp đã.', color: '#38bdf8' },
    { id: 'lauma', name: 'Lauma', jp: 'ラウマ', series: 'Genshin Impact', wiki: 'https://genshin-impact.fandom.com/wiki/Lauma', cut: true, fx: true, line: 'Ánh trăng dẫn lối cho tập tiếp theo.', color: '#2dd4bf' },
    { id: 'al-taihou', name: 'Taihou', jp: '大鳳', series: 'Azur Lane', wiki: 'https://azurlane.koumakan.jp/wiki/Taihou', cut: false, line: 'Chỉ huy ơi… video này chỉ dành cho ngài thôi.', color: '#dc2626' },
    { id: 'al-atago', name: 'Atago', jp: '愛宕', series: 'Azur Lane', wiki: 'https://azurlane.koumakan.jp/wiki/Atago', cut: false, line: 'Chị lo hết cho. Em cứ bấm Tạo video nhé.', color: '#f8fafc' },
    { id: 'al-takao', name: 'Takao', jp: '高雄', series: 'Azur Lane', wiki: 'https://azurlane.koumakan.jp/wiki/Takao', cut: false, line: 'Kỷ luật trước, lượt xem sau.', color: '#1e293b' },
    { id: 'al-bremerton', name: 'Bremerton', jp: 'ブレマートン', series: 'Azur Lane', wiki: 'https://azurlane.koumakan.jp/wiki/Bremerton', cut: false, line: 'Chụp thumbnail nào, cười lên!', color: '#f472b6' },
    { id: 'al-stlouis', name: 'St. Louis', jp: 'セントルイス', series: 'Azur Lane', wiki: 'https://azurlane.koumakan.jp/wiki/St._Louis', cut: false, line: 'Sang trọng là phải đúng giờ, cưng ạ.', color: '#3b82f6' },
    { id: 'al-sirius', name: 'Sirius', jp: 'シリアス', series: 'Azur Lane', wiki: 'https://azurlane.koumakan.jp/wiki/Sirius', cut: false, line: 'Thưa chủ nhân, bản dựng đã sẵn sàng.', color: '#e2e8f0' },
    { id: 'al-formidable', name: 'Formidable', jp: 'フォーミダブル', series: 'Azur Lane', wiki: 'https://azurlane.koumakan.jp/wiki/Formidable', cut: false, line: 'Một quý cô thì không bao giờ trễ hạn.', color: '#eab308' },
    { id: 'al-newjersey', name: 'New Jersey', jp: 'ニュージャージー', series: 'Azur Lane', wiki: 'https://azurlane.koumakan.jp/wiki/New_Jersey', cut: false, line: 'Honey, kênh này sẽ số một. Tin chị đi.', color: '#6366f1' },
    { id: 'al-shinano', name: 'Shinano', jp: '信濃', series: 'Azur Lane', wiki: 'https://azurlane.koumakan.jp/wiki/Shinano', cut: false, line: 'Thiếp vừa mơ thấy… video triệu view.', color: '#93c5fd' },
    { id: 'al-prinzeugen', name: 'Prinz Eugen', jp: 'プリンツ・オイゲン', series: 'Azur Lane', wiki: 'https://azurlane.koumakan.jp/wiki/Prinz_Eugen', cut: false, line: 'Ồ? Lại thêm một tập nữa à, thú vị đấy.', color: '#ef4444' },
    { id: 'al-baltimore', name: 'Baltimore', jp: 'ボルチモア', series: 'Azur Lane', wiki: 'https://azurlane.koumakan.jp/wiki/Baltimore', cut: false, line: 'Cứ giao cho tôi, xong ngay.', color: '#2563eb' },
    { id: 'al-musashi', name: 'Musashi', jp: '武蔵', series: 'Azur Lane', wiki: 'https://azurlane.koumakan.jp/wiki/Musashi', cut: false, line: 'Lại đây nào. Ta sẽ lo cả kênh này.', color: '#a855f7' },
    { id: 'al-implacable', name: 'Implacable', jp: 'インプラカブル', series: 'Azur Lane', wiki: 'https://azurlane.koumakan.jp/wiki/Implacable', cut: false, line: 'Xin hãy xưng tội… rằng chưa đăng video.', color: '#fca5a5' },
    { id: 'al-agir', name: 'Ägir', jp: 'エーギル', series: 'Azur Lane', wiki: 'https://azurlane.koumakan.jp/wiki/Ägir', cut: false, line: 'Quỳ xuống trước lịch đăng của ta.', color: '#b91c1c' },
    { id: 'al-bismarck', name: 'Bismarck', jp: 'ビスマルク', series: 'Azur Lane', wiki: 'https://azurlane.koumakan.jp/wiki/Bismarck', cut: false, line: 'Kế hoạch rõ ràng thì mới thắng.', color: '#f59e0b' },
    { id: 'al-friedrichdergrosse', name: 'Friedrich der Große', jp: 'フリードリヒ・デア・グローセ', series: 'Azur Lane', wiki: 'https://azurlane.koumakan.jp/wiki/Friedrich_der_Große', cut: false, line: 'Con ngoan, để ta soạn bản nhạc nền.', color: '#991b1b' },
    { id: 'al-grafzeppelin', name: 'Graf Zeppelin', jp: 'グラーフ・ツェッペリン', series: 'Azur Lane', wiki: 'https://azurlane.koumakan.jp/wiki/Graf_Zeppelin', cut: false, line: 'Mọi thứ rồi sẽ tàn… trừ video hay.', color: '#94a3b8' },
    { id: 'al-enterprise', name: 'Enterprise', jp: 'エンタープライズ', series: 'Azur Lane', wiki: 'https://azurlane.koumakan.jp/wiki/Enterprise', cut: false, line: 'Xuất kích. Mục tiêu: trang xu hướng.', color: '#60a5fa' },
    { id: 'al-hood', name: 'Hood', jp: 'フッド', series: 'Azur Lane', wiki: 'https://azurlane.koumakan.jp/wiki/Hood', cut: false, line: 'Thanh lịch trong từng khung hình.', color: '#38bdf8' },
    { id: 'al-illustrious', name: 'Illustrious', jp: 'イラストリアス', series: 'Azur Lane', wiki: 'https://azurlane.koumakan.jp/wiki/Illustrious', cut: false, line: 'Mong ánh sáng soi đường cho kênh của ngài.', color: '#e0e7ff' },
    { id: 'al-kashino', name: 'Kashino', jp: '樫野', series: 'Azur Lane', wiki: 'https://azurlane.koumakan.jp/wiki/Kashino', cut: false, line: 'Em… em chở hết tài nguyên tới rồi ạ.', color: '#7c3aed' },
    { id: 'al-noshiro', name: 'Noshiro', jp: '能代', series: 'Azur Lane', wiki: 'https://azurlane.koumakan.jp/wiki/Noshiro', cut: false, line: 'Lịch trình đã xếp gọn gàng rồi.', color: '#0ea5e9' },
    { id: 'al-azuma', name: 'Azuma', jp: '吾妻', series: 'Azur Lane', wiki: 'https://azurlane.koumakan.jp/wiki/Azuma', cut: false, line: 'Từ tốn thôi, chị kiểm tra lại một lượt nhé.', color: '#334155' },
    { id: 'al-chikuma', name: 'Chikuma', jp: '筑摩', series: 'Azur Lane', wiki: 'https://azurlane.koumakan.jp/wiki/Chikuma', cut: false, line: 'Đặt cược vào tập này đi, thắng chắc.', color: '#f97316' },
    { id: 'al-unzen', name: 'Unzen', jp: '雲仙', series: 'Azur Lane', wiki: 'https://azurlane.koumakan.jp/wiki/Unzen', cut: false, line: 'Nước trong thế này… hợp quay cảnh mở đầu.', color: '#2dd4bf' },
    { id: 'al-kearsarge', name: 'Kearsarge', jp: 'キアサージ', series: 'Azur Lane', wiki: 'https://azurlane.koumakan.jp/wiki/Kearsarge', cut: false, line: 'Số liệu nói rằng: đăng ngay bây giờ.', color: '#8b5cf6' },
    { id: 'al-brest', name: 'Brest', jp: 'ブレスト', series: 'Azur Lane', wiki: 'https://azurlane.koumakan.jp/wiki/Brest', cut: false, line: 'Nghỉ một lát rồi làm tiếp nhé?', color: '#fde047' },
    { id: 'al-marcopolo', name: 'Marco Polo', jp: 'マルコ・ポーロ', series: 'Azur Lane', wiki: 'https://azurlane.koumakan.jp/wiki/Marco_Polo', cut: false, line: 'Cả thế giới sẽ phải xem kênh này.', color: '#be123c' },
    { id: 'al-littorio', name: 'Littorio', jp: 'リットリオ', series: 'Azur Lane', wiki: 'https://azurlane.koumakan.jp/wiki/Littorio', cut: false, line: 'Nâng ly nào, vì một tập thật đẹp.', color: '#16a34a' },
    { id: 'al-dukeofyork', name: 'Duke of York', jp: 'デューク・オブ・ヨーク', series: 'Azur Lane', wiki: 'https://azurlane.koumakan.jp/wiki/Duke_of_York', cut: false, line: 'Bi kịch hay hài kịch? Kịch bản đâu.', color: '#db2777' },
    { id: 'al-roon', name: 'Roon', jp: 'ローン', series: 'Azur Lane', wiki: 'https://azurlane.koumakan.jp/wiki/Roon', cut: false, line: 'Chỉ huy sẽ xem video của em chứ… nhỉ?', color: '#dc2626' },
    { id: 'al-jeanbart', name: 'Jean Bart', jp: 'ジャン・バール', series: 'Azur Lane', wiki: 'https://azurlane.koumakan.jp/wiki/Jean_Bart', cut: false, line: 'Nói ít thôi. Đăng đi.', color: '#ea580c' },
    { id: 'al-richelieu', name: 'Richelieu', jp: 'リシュリュー', series: 'Azur Lane', wiki: 'https://azurlane.koumakan.jp/wiki/Richelieu', cut: false, line: 'Theo ý trời… và theo lịch đăng.', color: '#fbbf24' },
    { id: 'al-yorktownii', name: 'Yorktown II', jp: 'ヨークタウンII', series: 'Azur Lane', wiki: 'https://azurlane.koumakan.jp/wiki/Yorktown_II', cut: false, line: 'Ta trở lại rồi. Kênh này cũng sẽ vậy.', color: '#cbd5e1' },
    { id: 'al-alabama', name: 'Alabama', jp: 'アラバマ', series: 'Azur Lane', wiki: 'https://azurlane.koumakan.jp/wiki/Alabama', cut: false, line: 'Im lặng mà hiệu quả.', color: '#14b8a6' },
    { id: 'al-biloxi', name: 'Biloxi', jp: 'ビロクシ', series: 'Azur Lane', wiki: 'https://azurlane.koumakan.jp/wiki/Biloxi', cut: false, line: 'Lên xe đi, tới buổi ra mắt nào.', color: '#1d4ed8' },
    { id: 'al-cheshire', name: 'Cheshire', jp: 'チェシャー', series: 'Azur Lane', wiki: 'https://azurlane.koumakan.jp/wiki/Cheshire', cut: false, line: 'Meo~ tập mới đâu rồi chỉ huy ơi?', color: '#ec4899' },
    { id: 'al-amagi', name: 'Amagi', jp: '天城', series: 'Azur Lane', wiki: 'https://azurlane.koumakan.jp/wiki/Amagi', cut: false, line: 'Nước cờ này ta đã tính từ lâu.', color: '#7f1d1d' },
    { id: 'al-akagi', name: 'Akagi', jp: '赤城', series: 'Azur Lane', wiki: 'https://azurlane.koumakan.jp/wiki/Akagi', cut: false, line: 'Chỉ huy chỉ được xem kênh của Akagi thôi~', color: '#e11d48' },
    { id: 'al-kaga', name: 'Kaga', jp: '加賀', series: 'Azur Lane', wiki: 'https://azurlane.koumakan.jp/wiki/Kaga', cut: false, line: 'Yếu thì bị thuật toán nuốt. Mạnh lên.', color: '#60a5fa' },
    { id: 'al-hakuryuu', name: 'Hakuryuu', jp: '白龍', series: 'Azur Lane', wiki: 'https://azurlane.koumakan.jp/wiki/Hakuryuu', cut: false, line: 'Hừ, đấu một trận với bảng xếp hạng nào!', color: '#64748b' },
    { id: 'al-shimanto', name: 'Shimanto', jp: '四万十', series: 'Azur Lane', wiki: 'https://azurlane.koumakan.jp/wiki/Shimanto', cut: false, line: 'Mời chỉ huy dùng trà rồi duyệt video nhé.', color: '#f1f5f9' },
    { id: 'al-regensburg', name: 'Regensburg', jp: 'レーゲンスブルク', series: 'Azur Lane', wiki: 'https://azurlane.koumakan.jp/wiki/Regensburg', cut: false, line: 'Rồng thì phải giữ kho báu: lượt xem.', color: '#06b6d4' },
    { id: 'al-owari', name: 'Owari', jp: '尾張', series: 'Azur Lane', wiki: 'https://azurlane.koumakan.jp/wiki/Owari', cut: false, line: 'Cùng ta bước lên lễ đài trao giải nào.', color: '#fde68a' },
    { id: 'al-belfast', name: 'Belfast', jp: 'ベルファスト', series: 'Azur Lane', wiki: 'https://azurlane.koumakan.jp/wiki/Belfast', cut: false, line: 'Thưa chủ nhân, lịch đăng hôm nay đã sẵn sàng.', color: '#e2e8f0' },
    { id: 'al-pola', name: 'Pola', jp: 'ポーラ', series: 'Azur Lane', wiki: 'https://azurlane.koumakan.jp/wiki/Pola', cut: false, line: 'Lên hình nào! Hôm nay Pola là ngôi sao~', color: '#8b5cf6' },
    { id: 'al-vittorioveneto', name: 'Vittorio Veneto', jp: 'ヴィットリオ・ヴェネト', series: 'Azur Lane', wiki: 'https://azurlane.koumakan.jp/wiki/Vittorio_Veneto', cut: false, line: 'Nghỉ ngơi cũng là một phần của chiến lược.', color: '#fbbf24' },
    { id: 'al-drake', name: 'Drake', jp: 'ドレイク', series: 'Azur Lane', wiki: 'https://azurlane.koumakan.jp/wiki/Drake', cut: false, line: 'Kho báu lớn nhất là một kênh triệu sub.', color: '#94a3b8' },
    { id: 'al-tosa', name: 'Tosa', jp: '土佐', series: 'Azur Lane', wiki: 'https://azurlane.koumakan.jp/wiki/Tosa', cut: false, line: 'Chỉ kẻ mạnh mới được lên trang chủ.', color: '#93c5fd' },
    { id: 'nk-rapi', name: 'Rapi', jp: 'ラピ', series: 'NIKKE', wiki: 'https://nikke-goddess-of-victory-international.fandom.com/wiki/Rapi', cut: true, line: 'Đã nhận lệnh. Video sẽ xong đúng hạn, đạo diễn.', color: '#bc2a12' },
    { id: 'nk-rapiredhood', name: 'Rapi: Red Hood', jp: 'ラピ：レッドフード', series: 'NIKKE', wiki: 'https://nikke-goddess-of-victory-international.fandom.com/wiki/Rapi:_Red_Hood', cut: true, line: 'Ý chí của tiền bối ở trong tôi. Bấm máy thôi.', color: '#f22824' },
    { id: 'nk-anis', name: 'Anis', jp: 'アニス', series: 'NIKKE', wiki: 'https://nikke-goddess-of-victory-international.fandom.com/wiki/Anis', cut: true, line: 'Lại làm video nữa hả? Cho lon soda rồi tính.', color: '#cc803d' },
    { id: 'nk-anissparklingsummer', name: 'Anis: Sparkling Summer', jp: 'アニス：スパークリングサマー', series: 'NIKKE', wiki: 'https://nikke-goddess-of-victory-international.fandom.com/wiki/Anis:_Sparkling_Summer', cut: true, line: 'Hè rồi đó! Quay cảnh biển đi, soda tôi lo.', color: '#da8744' },
    { id: 'nk-helm', name: 'Helm', jp: 'ヘルム', series: 'NIKKE', wiki: 'https://nikke-goddess-of-victory-international.fandom.com/wiki/Helm', cut: true, line: 'Thuyền trưởng ra lệnh: nhổ neo, xuất bản!', color: '#4e85c2' },
    { id: 'nk-privaty', name: 'Privaty', jp: 'プリバティ', series: 'NIKKE', wiki: 'https://nikke-goddess-of-victory-international.fandom.com/wiki/Privaty', cut: true, line: 'Đ-đừng hiểu lầm, tôi chỉ tiện tay dựng giúp thôi!', color: '#476ab2' },
    { id: 'nk-scarlet', name: 'Scarlet', jp: '紅蓮', series: 'NIKKE', wiki: 'https://nikke-goddess-of-victory-international.fandom.com/wiki/Scarlet', cut: true, line: 'Một chén rượu, một đường kiếm, một thước phim hay.', color: '#6e49b6' },
    { id: 'nk-modernia', name: 'Modernia', jp: 'モダニア', series: 'NIKKE', wiki: 'https://nikke-goddess-of-victory-international.fandom.com/wiki/Modernia', cut: true, line: 'Đạo diễn ơi, video này… em xem cùng được không?', color: '#b2642d' },
    { id: 'nk-redhood', name: 'Red Hood', jp: 'レッドフード', series: 'NIKKE', wiki: 'https://nikke-goddess-of-victory-international.fandom.com/wiki/Red_Hood', cut: true, line: 'Bật nhạc lên nào hậu bối! Quay cho thật cháy!', color: '#f2001f' },
    { id: 'nk-crown', name: 'Crown', jp: 'クラウン', series: 'NIKKE', wiki: 'https://nikke-goddess-of-victory-international.fandom.com/wiki/Crown', cut: true, line: 'Nhà vua ban chiếu: kênh này phải rực rỡ.', color: '#b28847' },
    { id: 'nk-dorothy', name: 'Dorothy', jp: 'ドロシー', series: 'NIKKE', wiki: 'https://nikke-goddess-of-victory-international.fandom.com/wiki/Dorothy', cut: true, line: 'Chưa hoàn hảo thì chưa đăng. Làm lại khung này.', color: '#d5558d' },
    { id: 'nk-noir', name: 'Noir', jp: 'ノワール', series: 'NIKKE', wiki: 'https://nikke-goddess-of-victory-international.fandom.com/wiki/Noir', cut: true, line: 'Dựng xong… cho tôi ăn bánh cà rốt nhé.', color: '#e9925d' },
    { id: 'nk-blanc', name: 'Blanc', jp: 'ブラン', series: 'NIKKE', wiki: 'https://nikke-goddess-of-victory-international.fandom.com/wiki/Blanc', cut: true, line: 'Đặt cược vào video này đi, thắng lớn đó!', color: '#ec4899' },
    { id: 'nk-viper', name: 'Viper', jp: 'バイパー', series: 'NIKKE', wiki: 'https://nikke-goddess-of-victory-international.fandom.com/wiki/Viper', cut: true, line: 'Tiêu đề ngọt một chút, người ta sẽ bấm vào thôi~', color: '#bd3862' },
    { id: 'nk-sugar', name: 'Sugar', jp: 'シュガー', series: 'NIKKE', wiki: 'https://nikke-goddess-of-victory-international.fandom.com/wiki/Sugar', cut: true, line: 'Lên xe. Tôi chở video này về đích trước hạn.', color: '#b23a44' },
    { id: 'nk-mihara', name: 'Mihara', jp: 'ミハラ', series: 'NIKKE', wiki: 'https://nikke-goddess-of-victory-international.fandom.com/wiki/Mihara', cut: true, line: 'Nỗi đau ngày chạy deadline… tôi chia với đạo diễn.', color: '#ec4899' },
    { id: 'nk-yuni', name: 'Yuni', jp: 'ユニ', series: 'NIKKE', wiki: 'https://nikke-goddess-of-victory-international.fandom.com/wiki/Yuni', cut: true, line: 'Video dở là tôi phạt đó nha, đạo diễn~', color: '#c93560' },
    { id: 'nk-ludmilla', name: 'Ludmilla', jp: 'ルドミラ', series: 'NIKKE', wiki: 'https://nikke-goddess-of-victory-international.fandom.com/wiki/Ludmilla', cut: true, line: 'Nữ hoàng mùa đông cần người hầu biết dựng phim.', color: '#ca5251' },
    { id: 'nk-maiden', name: 'Maiden', jp: 'メイデン', series: 'NIKKE', wiki: 'https://nikke-goddess-of-victory-international.fandom.com/wiki/Maiden', cut: true, line: '…Đừng nhìn tôi. Nhìn bản dựng đi.', color: '#e90a46' },
    { id: 'nk-guillotine', name: 'Guillotine', jp: 'ギロチン', series: 'NIKKE', wiki: 'https://nikke-goddess-of-victory-international.fandom.com/wiki/Guillotine', cut: true, line: 'Hắc lực trong ta thức tỉnh… render bắt đầu!', color: '#b24338' },
    { id: 'nk-rosanna', name: 'Rosanna', jp: 'ロザンナ', series: 'NIKKE', wiki: 'https://nikke-goddess-of-victory-international.fandom.com/wiki/Rosanna', cut: true, line: 'Video nhạt là tội nặng nhất. Đừng để tôi chán.', color: '#f2d261' },
    { id: 'nk-sakura', name: 'Sakura', jp: 'サクラ', series: 'NIKKE', wiki: 'https://nikke-goddess-of-victory-international.fandom.com/wiki/Sakura', cut: true, line: 'Hoa nở đúng mùa, video đăng đúng giờ.', color: '#b22524' },
    { id: 'nk-mary', name: 'Mary', jp: 'メアリー', series: 'NIKKE', wiki: 'https://nikke-goddess-of-victory-international.fandom.com/wiki/Mary', cut: true, line: 'Kênh hơi sốt view nhỉ? Để tôi khám cho nào.', color: '#4761b2' },
    { id: 'nk-pepper', name: 'Pepper', jp: 'ペッパー', series: 'NIKKE', wiki: 'https://nikke-goddess-of-victory-international.fandom.com/wiki/Pepper', cut: true, line: 'Tiêm một mũi yêu thương vào video nè!', color: '#e35b7b' },
    { id: 'nk-marciana', name: 'Marciana', jp: 'マルチャーナ', series: 'NIKKE', wiki: 'https://nikke-goddess-of-victory-international.fandom.com/wiki/Marciana', cut: true, line: 'Bài hôm nay: làm sao để người xem ở lại.', color: '#b25547' },
    { id: 'nk-naga', name: 'Naga', jp: 'ナガ', series: 'NIKKE', wiki: 'https://nikke-goddess-of-victory-international.fandom.com/wiki/Naga', cut: true, line: 'Cứ làm đi, sai chỗ nào tôi sửa chỗ đó.', color: '#4767b2' },
    { id: 'nk-tia', name: 'Tia', jp: 'ティア', series: 'NIKKE', wiki: 'https://nikke-goddess-of-victory-international.fandom.com/wiki/Tia', cut: true, line: 'Em bấm nhầm nút rồi… nhưng video vẫn lên nè!', color: '#475fb2' },
    { id: 'nk-elegg', name: 'Elegg', jp: 'エレグ', series: 'NIKKE', wiki: 'https://nikke-goddess-of-victory-international.fandom.com/wiki/Elegg', cut: true, line: 'GG! Clip này lên top chắc luôn, đạo diễn.', color: '#f2df3c' },
    { id: 'nk-d', name: 'D', jp: 'D', series: 'NIKKE', wiki: 'https://nikke-goddess-of-victory-international.fandom.com/wiki/D', cut: true, line: 'Mục tiêu: cảnh thừa. Đã cắt gọn.', color: '#477ab2' },
    { id: 'nk-quency', name: 'Quency', jp: 'クエンシー', series: 'NIKKE', wiki: 'https://nikke-goddess-of-victory-international.fandom.com/wiki/Quency', cut: true, line: 'Trốn khỏi deadline á? Để tôi chỉ đường!', color: '#f1607e' },
    { id: 'nk-bay', name: 'Bay', jp: 'ベイ', series: 'NIKKE', wiki: 'https://nikke-goddess-of-victory-international.fandom.com/wiki/Bay', cut: true, line: 'Cố lên, cố lên! Thêm một video nữa nào!', color: '#f04058' },
    { id: 'nk-ade', name: 'Ade', jp: 'エード', series: 'NIKKE', wiki: 'https://nikke-goddess-of-victory-international.fandom.com/wiki/Ade', cut: true, line: 'Trường quay phải sạch bóng thì mới bấm máy.', color: '#bb744b' },
    { id: 'nk-emma', name: 'Emma', jp: 'エマ', series: 'NIKKE', wiki: 'https://nikke-goddess-of-victory-international.fandom.com/wiki/Emma', cut: true, line: 'Nghỉ một chút nhé, tôi nấu gì đó cho đạo diễn.', color: '#f22503' },
    { id: 'nk-eunhwa', name: 'Eunhwa', jp: 'ウンファ', series: 'NIKKE', wiki: 'https://nikke-goddess-of-victory-international.fandom.com/wiki/Eunhwa', cut: true, line: 'Chậm quá. Xuất bản đi rồi hẵng nói chuyện.', color: '#f2220e' },
    { id: 'nk-diesel', name: 'Diesel', jp: 'ディーゼル', series: 'NIKKE', wiki: 'https://nikke-goddess-of-victory-international.fandom.com/wiki/Diesel', cut: true, line: 'Chuyến tàu xuất bản sắp chạy, mời lên toa!', color: '#4372e6' },
    { id: 'nk-brid', name: 'Brid', jp: 'ブリッド', series: 'NIKKE', wiki: 'https://nikke-goddess-of-victory-international.fandom.com/wiki/Brid', cut: true, line: 'Lịch đăng lệch một phút cũng là trễ.', color: '#4071e1' },
    { id: 'nk-folkwang', name: 'Folkwang', jp: 'フォルクヴァン', series: 'NIKKE', wiki: 'https://nikke-goddess-of-victory-international.fandom.com/wiki/Folkwang', cut: true, line: 'Tuýt! Hết giờ nghỉ, ba video nữa rồi về!', color: '#4e71ea' },
    { id: 'nk-yulha', name: 'Yulha', jp: 'ユルハ', series: 'NIKKE', wiki: 'https://nikke-goddess-of-victory-international.fandom.com/wiki/Yulha', cut: true, line: 'Lại tăng ca… xong video này tôi phải uống một ly.', color: '#bf334d' },
    { id: 'nk-volume', name: 'Volume', jp: 'ボリューム', series: 'NIKKE', wiki: 'https://nikke-goddess-of-victory-international.fandom.com/wiki/Volume', cut: true, line: 'Vặn hết cỡ lên! Video này phải thật to!', color: '#ec665e' },
    { id: 'nk-maxwell', name: 'Maxwell', jp: 'マクスウェル', series: 'NIKKE', wiki: 'https://nikke-goddess-of-victory-international.fandom.com/wiki/Maxwell', cut: true, line: 'Tôi vừa chế máy render mới, thử liền không?', color: '#f2a44a' },
    { id: 'nk-julia', name: 'Julia', jp: 'ジュリア', series: 'NIKKE', wiki: 'https://nikke-goddess-of-victory-international.fandom.com/wiki/Julia', cut: true, line: 'Thước phim này còn thiếu một khúc vĩ cầm buồn.', color: '#c77f50' },
    { id: 'nk-harran', name: 'Harran', jp: 'ハラン', series: 'NIKKE', wiki: 'https://nikke-goddess-of-victory-international.fandom.com/wiki/Harran', cut: true, line: 'Cảnh nào yếu thì để ta tiễn nó đi.', color: '#c63f89' },
    { id: 'nk-isabel', name: 'Isabel', jp: 'イサベル', series: 'NIKKE', wiki: 'https://nikke-goddess-of-victory-international.fandom.com/wiki/Isabel', cut: true, line: 'Đạo diễn chỉ cần nhìn video của em thôi, nhé?', color: '#7c47b2' },
    { id: 'nk-rupee', name: 'Rupee', jp: 'ルピー', series: 'NIKKE', wiki: 'https://nikke-goddess-of-victory-international.fandom.com/wiki/Rupee', cut: true, line: 'Video xịn thì phải có đồ xịn! Đi mua sắm thôi!', color: '#f2ce14' },
    { id: 'nk-yan', name: 'Yan', jp: 'ヤン', series: 'NIKKE', wiki: 'https://nikke-goddess-of-victory-international.fandom.com/wiki/Yan', cut: true, line: 'Tiết kiệm từng giây render cũng là tiền đó.', color: '#b9394a' },
    { id: 'nk-dolla', name: 'Dolla', jp: 'ドラー', series: 'NIKKE', wiki: 'https://nikke-goddess-of-victory-international.fandom.com/wiki/Dolla', cut: true, line: 'Hợp đồng quảng cáo để tôi đàm phán.', color: '#b2476d' },
    { id: 'nk-cinderella', name: 'Cinderella', jp: 'シンデレラ', series: 'NIKKE', wiki: 'https://nikke-goddess-of-victory-international.fandom.com/wiki/Cinderella', cut: true, line: 'Khung hình phải đẹp như ta thì mới được đăng.', color: '#ec4899' },
    { id: 'nk-grave', name: 'Grave', jp: 'グレイブ', series: 'NIKKE', wiki: 'https://nikke-goddess-of-victory-international.fandom.com/wiki/Grave', cut: true, line: 'Máy hỏng thì đưa đây. Phim cũ tôi cũng cứu được.', color: '#b22518' },
    { id: 'nk-rouge', name: 'Rouge', jp: 'ルージュ', series: 'NIKKE', wiki: 'https://nikke-goddess-of-victory-international.fandom.com/wiki/Rouge', cut: true, line: 'Lá bài nói rằng: hôm nay đăng là trúng lớn.', color: '#b31a38' },
    { id: 'nk-rapunzel', name: 'Rapunzel', jp: 'ラプンツェル', series: 'NIKKE', wiki: 'https://nikke-goddess-of-victory-international.fandom.com/wiki/Rapunzel', cut: true, line: 'Xin cầu phúc cho video này bình an lên sóng.', color: '#4aadb9' },
    { id: 'nk-moran', name: 'Moran', jp: 'モラン', series: 'NIKKE', wiki: 'https://nikke-goddess-of-victory-international.fandom.com/wiki/Moran', cut: true, line: 'Đã hứa đăng hôm nay thì phải giữ chữ tín.', color: '#c59321' },
    { id: 'nk-guilty', name: 'Guilty', jp: 'ギルティ', series: 'NIKKE', wiki: 'https://nikke-goddess-of-victory-international.fandom.com/wiki/Guilty', cut: true, line: 'Em… lỡ tay bóp méo ổ cứng rồi. Xin lỗi ạ.', color: '#90b22b' },
    { id: 'nk-crow', name: 'Crow', jp: 'クロウ', series: 'NIKKE', wiki: 'https://nikke-goddess-of-victory-international.fandom.com/wiki/Crow', cut: true, line: 'Phá luật một chút, video mới đáng xem.', color: '#e6534a' },
    { id: 'nk-frima', name: 'Frima', jp: 'プリム', series: 'NIKKE', wiki: 'https://nikke-goddess-of-victory-international.fandom.com/wiki/Frima', cut: true, line: 'Buồn ngủ quá… máy cứ render, tôi chợp mắt tí.', color: '#b22350' },
    { id: 'nk-poli', name: 'Poli', jp: 'ポリ', series: 'NIKKE', wiki: 'https://nikke-goddess-of-victory-international.fandom.com/wiki/Poli', cut: true, line: 'Báo cáo! Kênh an toàn, không vi phạm bản quyền!', color: '#4747b2' },
    { id: 'nk-miranda', name: 'Miranda', jp: 'ミランダ', series: 'NIKKE', wiki: 'https://nikke-goddess-of-victory-international.fandom.com/wiki/Miranda', cut: true, line: 'Tin tôi đi, ai xem video này cũng thành bạn mình!', color: '#db585d' },
    { id: 'nk-soda', name: 'Soda', jp: 'ソーダ', series: 'NIKKE', wiki: 'https://nikke-goddess-of-victory-international.fandom.com/wiki/Soda', cut: true, line: 'Á, em làm đổ trà lên bàn phím… để em lau liền!', color: '#f2af0b' },
    { id: 'nk-papillon', name: 'Papillon', jp: 'パピヨン', series: 'NIKKE', wiki: 'https://nikke-goddess-of-victory-international.fandom.com/wiki/Papillon', cut: true, line: 'Nhìn tôi này! Ống kính phải hướng về cánh bướm.', color: '#b23b69' },
    { id: 'nk-phantom', name: 'Phantom', jp: 'ファントム', series: 'NIKKE', wiki: 'https://nikke-goddess-of-victory-international.fandom.com/wiki/Phantom', cut: true, line: 'Đêm nay tôi sẽ đánh cắp… ánh nhìn của khán giả.', color: '#6f47b2' },
    { id: 'nk-mana', name: 'Mana', jp: 'マナ', series: 'NIKKE', wiki: 'https://nikke-goddess-of-victory-international.fandom.com/wiki/Mana', cut: true, line: 'Dữ liệu cho thấy: đăng lúc tám giờ là tối ưu.', color: '#3d95b2' },
    { id: 'nk-trina', name: 'Trina', jp: 'トリナ', series: 'NIKKE', wiki: 'https://nikke-goddess-of-victory-international.fandom.com/wiki/Trina', cut: true, line: 'Kênh như cây non, tưới đều mỗi ngày sẽ lớn.', color: '#ec4899' },
    { id: 'nk-flora', name: 'Flora', jp: 'フローラ', series: 'NIKKE', wiki: 'https://nikke-goddess-of-victory-international.fandom.com/wiki/Flora', cut: true, line: 'Tặng đạo diễn bó hoa, mừng video mới nở.', color: '#8a47b2' },
    { id: 'nk-leona', name: 'Leona', jp: 'レオナ', series: 'NIKKE', wiki: 'https://nikke-goddess-of-victory-international.fandom.com/wiki/Leona', cut: true, line: 'Thêm cảnh sư tử vào đi, bảo đảm dễ thương!', color: '#b94a68' },
    { id: 'nk-milk', name: 'Milk', jp: 'ミルク', series: 'NIKKE', wiki: 'https://nikke-goddess-of-victory-international.fandom.com/wiki/Milk', cut: true, line: 'Ai chê video của đạo diễn, cứ để tôi nói chuyện.', color: '#ec4899' },
    { id: 'nk-tove', name: 'Tove', jp: 'トーブ', series: 'NIKKE', wiki: 'https://nikke-goddess-of-victory-international.fandom.com/wiki/Tove', cut: true, line: 'Đồ nghề đủ cả rồi! Dựng trại, dựng luôn video!', color: '#d86009' },
    { id: 'nk-delta', name: 'Delta', jp: 'デルタ', series: 'NIKKE', wiki: 'https://nikke-goddess-of-victory-international.fandom.com/wiki/Delta', cut: true, line: 'Đã trinh sát xong xu hướng. Chờ lệnh khai hỏa.', color: '#dd9a58' },
    { id: 'nk-aria', name: 'Aria', jp: 'アリア', series: 'NIKKE', wiki: 'https://nikke-goddess-of-victory-international.fandom.com/wiki/Aria', cut: true, line: 'Khúc aria này… xin dành cho đoạn kết của phim.', color: '#b29747' },
    { id: 'nicole', name: 'Nicole Demara', jp: 'ニコ', series: 'Zenless Zone Zero', wiki: 'https://zenless-zone-zero.fandom.com/wiki/Nicole_Demara', cut: true, line: 'Việc gì cũng nhận, miễn là kênh có lãi.', color: '#b77049' },
    { id: 'pulchra', name: 'Pulchra Fellini', jp: 'プルクラ', series: 'Zenless Zone Zero', wiki: 'https://zenless-zone-zero.fandom.com/wiki/Pulchra_Fellini', cut: true, line: 'Hợp đồng đã ký thì làm tới nơi tới chốn.', color: '#e0b25a' },
  ];
  // animated pictures (Tenor), shown on the cover's little screen and by the guide
  const GIFS = {
    yor1: 'https://tenor.com/search/yor-forger-gifs', tifa1: 'https://tenor.com/search/tifa-lockhart-gifs', yae1: 'https://tenor.com/search/yae-miko-gifs', yae2: 'https://tenor.com/search/yae-miko-gifs',
    raiden2: 'https://tenor.com/search/raiden-shogun-gifs', hancock1: 'https://tenor.com/search/boa-hancock-gifs', '2b1': 'https://tenor.com/search/2b-nier-gifs', makima1: 'https://tenor.com/search/makima-gifs',
    kafka1: 'https://tenor.com/search/kafka-honkai-star-rail-gifs', blackswan1: 'https://tenor.com/search/black-swan-honkai-star-rail-gifs', himeko1: 'https://tenor.com/search/himeko-honkai-star-rail-gifs', jingliu1: 'https://tenor.com/search/jingliu-honkai-star-rail-gifs', ruanmei1: 'https://tenor.com/search/ruan-mei-honkai-star-rail-gifs', yelan1: 'https://tenor.com/search/yelan-genshin-gifs', shenhe1: 'https://tenor.com/search/shenhe-genshin-gifs', eula1: 'https://tenor.com/search/eula-genshin-gifs', ningguang1: 'https://tenor.com/search/ningguang-genshin-gifs', beidou1: 'https://tenor.com/search/beidou-genshin-gifs', navia1: 'https://tenor.com/search/navia-genshin-gifs', arlecchino1: 'https://tenor.com/search/arlecchino-genshin-gifs', mavuika1: 'https://tenor.com/search/mavuika-genshin-gifs', albedo1: 'https://tenor.com/search/albedo-overlord-anime-gifs', mitsuri1: 'https://tenor.com/search/mitsuri-kanroji-gifs', aerith1: 'https://tenor.com/search/aerith-final-fantasy-gifs', jade1: 'https://tenor.com/search/jade-honkai-star-rail-gifs', clorinde1: 'https://tenor.com/search/clorinde-genshin-gifs', miyabi1: 'https://tenor.com/search/miyabi-zenless-zone-zero-gifs', evelyn1: 'https://tenor.com/search/evelyn-zenless-zone-zero-gifs', yanagi1: 'https://tenor.com/search/yanagi-zenless-zone-zero-gifs', feixiao1: 'https://tenor.com/search/feixiao-honkai-star-rail-gifs', changli1: 'https://tenor.com/search/changli-wuthering-waves-gifs', yinlin1: 'https://tenor.com/search/yinlin-wuthering-waves-gifs', topaz1: 'https://tenor.com/search/topaz-honkai-star-rail-gifs', lingsha1: 'https://honkai-star-rail.fandom.com/wiki/Lingsha', hysilens1: 'https://honkai-star-rail.fandom.com/wiki/Hysilens', serval1: 'https://honkai-star-rail.fandom.com/wiki/Serval',
  };
  // more than one picture of the same character: the cover shows a different one on each page
  const ALTS = { /*nza*/miyabi: ['miyabi-2'], yanagi: ['yanagi-2'], evelyn: ['evelyn-2'], astra: ['astra-2'], jane: ['jane-2'], zhuyuan: ['zhuyuan-2'], rina: ['rina-2'], burnice: ['burnice-2'], yixuan: ['yixuan-2'], caesar: ['caesar-2'], trigger: ['trigger-2'], nicole: ['nicole-2'], pulchra: ['pulchra-2'], /*nze*/ 'al-taihou': ['al-taihou-2', 'al-taihou-3', 'al-taihou-4', 'al-taihou-5'], 'al-takao': ['al-takao-2'], 'al-bremerton': ['al-bremerton-2', 'al-bremerton-3', 'al-bremerton-4'], 'al-stlouis': ['al-stlouis-2'], 'al-sirius': ['al-sirius-2'], 'al-formidable': ['al-formidable-2'], 'al-newjersey': ['al-newjersey-2', 'al-newjersey-3', 'al-newjersey-4'], 'al-shinano': ['al-shinano-2', 'al-shinano-3', 'al-shinano-4'], 'al-prinzeugen': ['al-prinzeugen-2', 'al-prinzeugen-3', 'al-prinzeugen-4'], 'al-baltimore': ['al-baltimore-2', 'al-baltimore-3', 'al-baltimore-4', 'al-baltimore-5'], 'al-musashi': ['al-musashi-2', 'al-musashi-3'], 'al-agir': ['al-agir-2', 'al-agir-3'], 'al-bismarck': ['al-bismarck-2'], 'al-friedrichdergrosse': ['al-friedrichdergrosse-2', 'al-friedrichdergrosse-3', 'al-friedrichdergrosse-4'], 'al-enterprise': ['al-enterprise-2', 'al-enterprise-3'], 'al-hood': ['al-hood-2', 'al-hood-3', 'al-hood-4'], 'al-illustrious': ['al-illustrious-2', 'al-illustrious-3'], 'al-kashino': ['al-kashino-2', 'al-kashino-3'], 'al-noshiro': ['al-noshiro-2', 'al-noshiro-3', 'al-noshiro-4'], 'al-azuma': ['al-azuma-2'], 'al-kearsarge': ['al-kearsarge-2', 'al-kearsarge-3'], 'al-brest': ['al-brest-2'], 'al-littorio': ['al-littorio-2', 'al-littorio-3'], 'al-dukeofyork': ['al-dukeofyork-2'], 'al-roon': ['al-roon-2', 'al-roon-3'], 'al-jeanbart': ['al-jeanbart-2', 'al-jeanbart-3'], 'al-richelieu': ['al-richelieu-2'], 'al-yorktownii': ['al-yorktownii-2'], 'al-alabama': ['al-alabama-2'], 'al-biloxi': ['al-biloxi-2', 'al-biloxi-3'], 'al-cheshire': ['al-cheshire-2', 'al-cheshire-3', 'al-cheshire-4'], 'al-amagi': ['al-amagi-2'], 'al-akagi': ['al-akagi-2', 'al-akagi-3'], 'al-kaga': ['al-kaga-2', 'al-kaga-3', 'al-kaga-4'], 'al-hakuryuu': ['al-hakuryuu-2', 'al-hakuryuu-3', 'al-hakuryuu-4'], 'al-shimanto': ['al-shimanto-2'], 'al-regensburg': ['al-regensburg-2'], 'al-owari': ['al-owari-2'], 'al-belfast': ['al-belfast-2'], yae: ['yae-2'], raiden: ['raiden-2'], shenhe: ['shenhe-2'], ningguang: ['ningguang-2'], lisa: ['lisa-2'], beidou: ['beidou-2'] };
  // where the face is in each picture (% from the left, % from the top), the picture's real size in pixels (it is never
  // shown bigger than that) and how much of its height the figure takes (%): the cover frames every character by her face
  const FOCUS = {
    /*nz*/ 'nk-rapi': [56, 14, 491, 1069, 95], 'nk-rapiredhood': [48, 15, 465, 812, 95], 'nk-anis': [46, 15, 415, 877, 95], 'nk-anissparklingsummer': [36, 32.5, 641, 992, 95], 'nk-helm': [50, 12.5, 908, 1249, 95], 'nk-privaty': [56, 11, 582, 1032, 95], 'nk-scarlet': [44.5, 19.5, 884, 971, 95], 'nk-modernia': [54.5, 12, 856, 982, 95], 'nk-redhood': [59, 17, 888, 987, 95], 'nk-crown': [56.5, 14.5, 973, 1095, 95], 'nk-dorothy': [37, 11, 504, 903, 95], 'nk-noir': [50.5, 18.5, 857, 1398, 95], 'nk-blanc': [52, 18.5, 1011, 1394, 95], 'nk-viper': [50, 11.5, 360, 965, 95], 'nk-sugar': [47, 13.5, 932, 1048, 95], 'nk-mihara': [47.5, 11.5, 530, 945, 95], 'nk-yuni': [42.5, 13.5, 542, 961, 95], 'nk-ludmilla': [38.5, 15, 666, 943, 95], 'nk-maiden': [54, 14, 798, 1009, 95], 'nk-guillotine': [38, 15, 416, 719, 95], 'nk-rosanna': [48.5, 11, 1049, 2200, 95], 'nk-sakura': [55.5, 13.5, 1063, 2152, 95], 'nk-mary': [35.5, 13.5, 342, 709, 95], 'nk-pepper': [57, 14, 317, 719, 95], 'nk-marciana': [58.5, 11, 479, 948, 95], 'nk-naga': [54, 12, 302, 809, 95], 'nk-tia': [50, 13.5, 781, 1626, 95], 'nk-elegg': [56.5, 14, 398, 742, 95], 'nk-d': [61, 11.5, 664, 927, 95], 'nk-quency': [45, 15, 504, 949, 95], 'nk-bay': [43, 15, 434, 856, 95], 'nk-ade': [44, 11.5, 388, 902, 95], 'nk-emma': [59, 12, 415, 1109, 95], 'nk-eunhwa': [67, 19.5, 413, 1007, 95], 'nk-diesel': [40, 13, 665, 1064, 95], 'nk-brid': [46.5, 14, 987, 1126, 95], 'nk-folkwang': [55, 11, 341, 948, 95], 'nk-yulha': [57, 11, 412, 872, 95], 'nk-volume': [48, 20.5, 573, 924, 95], 'nk-maxwell': [46.5, 11.5, 999, 1083, 95], 'nk-julia': [54.5, 12, 777, 1056, 95], 'nk-harran': [57.5, 18.5, 894, 1003, 95], 'nk-isabel': [49.5, 13, 1024, 834, 95], 'nk-rupee': [42, 15.5, 493, 922, 95], 'nk-yan': [54, 11.5, 653, 847, 95], 'nk-dolla': [41.5, 16, 474, 1079, 95], 'nk-cinderella': [44.5, 11.5, 916, 848, 95], 'nk-grave': [45, 9, 577, 840, 95], 'nk-rouge': [55, 11.5, 664, 937, 95], 'nk-rapunzel': [47.5, 18.5, 779, 916, 95], 'nk-moran': [60, 9.5, 441, 860, 95], 'nk-guilty': [63.5, 15.5, 538, 922, 95], 'nk-crow': [57, 9.5, 485, 943, 95], 'nk-frima': [47.5, 13, 462, 860, 95], 'nk-poli': [35, 14.5, 626, 894, 95], 'nk-miranda': [39, 15, 391, 731, 95], 'nk-soda': [47.5, 12, 572, 821, 95], 'nk-papillon': [60.5, 15, 1286, 1322, 95], 'nk-phantom': [55, 18.5, 483, 855, 95], 'nk-mana': [56.5, 12, 309, 883, 95], 'nk-trina': [54.5, 17.5, 552, 1024, 95], 'nk-flora': [46.5, 23.5, 536, 818, 95], 'nk-leona': [62.5, 16.5, 555, 947, 95], 'nk-milk': [51, 14, 343, 1015, 95], 'nk-tove': [55.5, 14, 376, 895, 95], 'nk-delta': [57, 11.5, 444, 794, 95], 'nk-aria': [55.5, 11.5, 395, 901, 95], 'miyabi-2': [55, 45, 2200, 921, 55], 'yanagi-2': [70, 45, 1800, 1080, 55], 'evelyn-2': [25, 25, 2200, 921, 55], 'astra-2': [60, 45, 1928, 1080, 55], 'jane-2': [65, 30, 2200, 950, 55], 'zhuyuan-2': [60, 50, 1920, 1080, 55], 'rina-2': [58, 40, 1920, 1080, 55], 'burnice-2': [35, 45, 1740, 1080, 55], 'yixuan-2': [35, 50, 1960, 1080, 55], 'caesar-2': [35, 30, 2200, 921, 55], 'trigger-2': [55, 30, 2200, 921, 55], nicole: [50, 9, 1078, 1904, 95], 'nicole-2': [60, 30, 1920, 1080, 55], pulchra: [50, 9, 1205, 2048, 95], 'pulchra-2': [70, 20, 2176, 1080, 55],
    /*al*/ 'al-taihou': [62, 18, 1792, 2048, 60], 'al-taihou-2': [52, 48, 2016, 1792, 35], 'al-taihou-3': [35, 42, 2048, 1197, 45], 'al-taihou-4': [37, 22, 2048, 1081, 50], 'al-taihou-5': [52, 22, 1603, 2047, 45], 'al-atago': [42, 60, 1952, 2048, 40], 'al-takao': [49, 26, 2048, 1439, 60], 'al-takao-2': [42, 45, 2048, 1814, 40], 'al-bremerton': [45, 22, 1868, 2048, 70], 'al-bremerton-2': [55, 28, 2048, 2036, 45], 'al-bremerton-3': [48, 28, 2048, 1718, 50], 'al-bremerton-4': [55, 22, 2048, 1142, 40], 'al-stlouis': [30, 42, 2048, 1138, 55], 'al-stlouis-2': [62, 42, 2047, 1678, 50], 'al-sirius': [40, 30, 2048, 1526, 60], 'al-sirius-2': [50, 28, 2048, 1474, 40], 'al-formidable': [48, 28, 2048, 1153, 60], 'al-formidable-2': [52, 12, 2048, 1380, 60], 'al-newjersey': [53, 38, 2048, 1277, 45], 'al-newjersey-2': [40, 30, 2047, 1533, 60], 'al-newjersey-3': [58, 42, 2048, 1650, 55], 'al-newjersey-4': [45, 28, 2048, 1145, 45], 'al-shinano': [50, 36, 2048, 1776, 45], 'al-shinano-2': [62, 42, 2048, 1789, 45], 'al-shinano-3': [48, 42, 2048, 1177, 45], 'al-shinano-4': [45, 30, 2048, 1693, 55], 'al-prinzeugen': [45, 48, 2048, 1778, 45], 'al-prinzeugen-2': [60, 40, 2048, 1183, 60], 'al-prinzeugen-3': [45, 45, 1726, 2048, 40], 'al-prinzeugen-4': [45, 35, 2048, 1698, 50], 'al-baltimore': [45, 25, 2048, 1808, 70], 'al-baltimore-2': [38, 15, 1516, 2048, 70], 'al-baltimore-3': [48, 32, 2048, 1158, 35], 'al-baltimore-4': [50, 28, 2048, 1990, 40], 'al-baltimore-5': [45, 22, 2048, 1914, 60], 'al-musashi': [40, 35, 2048, 1166, 45], 'al-musashi-2': [50, 32, 1761, 2048, 40], 'al-musashi-3': [40, 28, 2048, 1897, 40], 'al-implacable': [50, 38, 2048, 1406, 40], 'al-agir': [45, 55, 1938, 2048, 50], 'al-agir-2': [27, 28, 2048, 1921, 50], 'al-agir-3': [38, 28, 2048, 1436, 45], 'al-bismarck': [55, 38, 2048, 1892, 55], 'al-bismarck-2': [52, 42, 2048, 1259, 40], 'al-friedrichdergrosse': [52, 42, 2048, 1189, 55], 'al-friedrichdergrosse-2': [42, 38, 2048, 1479, 45], 'al-friedrichdergrosse-3': [45, 35, 2048, 1208, 60], 'al-friedrichdergrosse-4': [50, 28, 2048, 1500, 45], 'al-grafzeppelin': [58, 28, 2048, 1170, 50], 'al-enterprise': [45, 30, 2048, 1854, 60], 'al-enterprise-2': [48, 22, 2048, 1209, 55], 'al-enterprise-3': [48, 28, 2048, 1870, 55], 'al-hood': [52, 28, 2048, 1174, 60], 'al-hood-2': [52, 28, 2048, 1660, 50], 'al-hood-3': [48, 30, 1776, 2048, 45], 'al-hood-4': [42, 32, 2048, 1706, 40], 'al-illustrious': [52, 38, 2048, 2004, 50], 'al-illustrious-2': [48, 28, 2048, 1173, 50], 'al-illustrious-3': [48, 35, 2048, 1257, 45], 'al-kashino': [38, 22, 2047, 1412, 80], 'al-kashino-2': [28, 55, 2048, 1753, 55], 'al-kashino-3': [38, 40, 2048, 1944, 45], 'al-noshiro': [42, 45, 2048, 1132, 40], 'al-noshiro-2': [45, 50, 2048, 2048, 45], 'al-noshiro-3': [45, 45, 1504, 1099, 35], 'al-noshiro-4': [50, 55, 1810, 2048, 45], 'al-azuma': [55, 22, 2048, 1735, 60], 'al-azuma-2': [52, 35, 2048, 1692, 45], 'al-chikuma': [52, 38, 2048, 1302, 45], 'al-unzen': [50, 30, 2048, 1169, 45], 'al-kearsarge': [60, 45, 1952, 2048, 45], 'al-kearsarge-2': [52, 28, 2048, 1166, 40], 'al-kearsarge-3': [50, 38, 2048, 1109, 50], 'al-brest': [60, 42, 2048, 1224, 40], 'al-brest-2': [35, 38, 2048, 1813, 45], 'al-marcopolo': [45, 35, 1750, 2048, 60], 'al-littorio': [38, 15, 2048, 1429, 80], 'al-littorio-2': [48, 45, 2004, 2048, 45], 'al-littorio-3': [50, 40, 2048, 1863, 45], 'al-dukeofyork': [45, 35, 2048, 1125, 55], 'al-dukeofyork-2': [48, 28, 2048, 1610, 55], 'al-roon': [50, 28, 2045, 1630, 60], 'al-roon-2': [50, 45, 2048, 1163, 40], 'al-roon-3': [50, 42, 2048, 1205, 40], 'al-jeanbart': [38, 28, 2048, 1135, 45], 'al-jeanbart-2': [48, 42, 2048, 1508, 45], 'al-jeanbart-3': [48, 28, 2048, 1926, 50], 'al-richelieu': [55, 40, 2048, 1818, 50], 'al-richelieu-2': [47, 37, 1976, 2048, 40], 'al-yorktownii': [32, 32, 2048, 1208, 45], 'al-yorktownii-2': [48, 40, 1943, 2048, 45], 'al-alabama': [45, 28, 2048, 1984, 60], 'al-alabama-2': [47, 22, 2048, 1170, 45], 'al-biloxi': [38, 38, 2013, 2048, 55], 'al-biloxi-2': [48, 35, 2048, 2036, 50], 'al-biloxi-3': [42, 32, 2048, 1972, 50], 'al-cheshire': [50, 28, 1872, 2048, 55], 'al-cheshire-2': [50, 42, 2048, 1737, 50], 'al-cheshire-3': [52, 38, 2046, 1733, 40], 'al-cheshire-4': [38, 45, 2048, 1807, 45], 'al-amagi': [38, 28, 2048, 1566, 55], 'al-amagi-2': [50, 22, 1934, 2048, 60], 'al-akagi': [55, 28, 1742, 2048, 60], 'al-akagi-2': [50, 30, 2048, 2026, 55], 'al-akagi-3': [50, 35, 2048, 1885, 55], 'al-kaga': [42, 27, 2048, 1984, 45], 'al-kaga-2': [52, 38, 1729, 2048, 50], 'al-kaga-3': [50, 38, 1790, 2048, 55], 'al-kaga-4': [50, 30, 2047, 2047, 55], 'al-hakuryuu': [52, 40, 2048, 1903, 50], 'al-hakuryuu-2': [48, 22, 2048, 1576, 60], 'al-hakuryuu-3': [50, 42, 2048, 1377, 40], 'al-hakuryuu-4': [48, 22, 2048, 1142, 45], 'al-shimanto': [52, 38, 2048, 1332, 40], 'al-shimanto-2': [47, 28, 2048, 1206, 45], 'al-regensburg': [48, 38, 2048, 1232, 45], 'al-regensburg-2': [50, 22, 2048, 1612, 65], 'al-owari': [52, 44, 2048, 1364, 45], 'al-owari-2': [50, 45, 2048, 1869, 40], 'al-belfast': [28, 18, 1800, 1356, 70], 'al-belfast-2': [40, 30, 1918, 2048, 55], 'al-pola': [45, 35, 2048, 1616, 60], 'al-vittorioveneto': [35, 52, 2048, 1281, 55], 'al-drake': [45, 35, 2048, 1740, 60], 'al-tosa': [50, 38, 2024, 2048, 55],
    feixiao: [53, 42, 2048, 2048, 40], topaz: [52, 28, 2048, 2048, 45], lingsha: [48, 42, 2048, 2048, 30], cerydra: [55, 35, 1999, 2025, 45], hysilens: [33, 40, 2026, 2027, 35], serval: [55, 42, 2044, 1606, 50], natasha: [55, 22, 2048, 2048, 60], yukong: [47, 37, 2048, 2048, 40], dahlia: [45, 30, 1995, 1895, 55], miyabi: [50, 14, 1521, 2400, 90], yanagi: [32, 10, 1441, 2048, 92], evelyn: [53, 6, 1429, 2048, 96], astra: [47, 9, 1186, 2048, 95], jane: [47, 8, 1094, 2048, 95], zhuyuan: [45, 12, 905, 2048, 95], rina: [45, 10, 1542, 2012, 92], burnice: [55, 10, 1329, 2048, 92], yixuan: [55, 8, 1481, 2048, 95], caesar: [55, 12, 1414, 1907, 92], trigger: [42, 8, 1390, 2362, 95], yinlin: [43, 32, 2048, 1680, 40], changli: [35, 45, 2048, 2048, 40], camellya: [50, 38, 2016, 2048, 25], carlotta: [58, 45, 2041, 1782, 30], cantarella: [50, 31, 2048, 1646, 40], shorekeeper: [37, 35, 2048, 2030, 45], phrolova: [47, 28, 2200, 2046, 35], augusta: [48, 35, 2048, 1873, 30], chiori: [47, 30, 1220, 1118, 55], emilie: [47, 30, 1264, 1186, 60], skirk: [42, 22, 1735, 1024, 60], sara: [50, 12, 1638, 1379, 80], escoffier: [55, 22, 1338, 1020, 70], lauma: [48, 30, 1299, 1024, 55],
    '2b': [52, 6, 624, 1200, 95], acheron: [50, 27, 1100, 1237, 50], aerith: [61, 6, 904, 1398, 97], aglaea: [61, 14, 1500, 1361, 48], albedo: [50, 18, 1000, 1200, 85], arlecchino: [47, 34, 1203, 1021, 60],
    beidou: [52, 23, 850, 701, 70], 'beidou-2': [40, 23, 787, 1400, 80], blackswan: [41, 24, 1100, 887, 55], candace: [52, 31, 1017, 1027, 60], clorinde: [56, 26, 1423, 1220, 52], dehya: [52, 22, 1169, 923, 70],
    eula: [49, 22, 1500, 1447, 70], hancock: [55, 10, 582, 1200, 100], himeko: [51, 50, 1100, 1231, 50], jade: [54, 31, 1222, 1500, 50], jean: [45, 24, 1500, 1472, 65], jingliu: [49, 23, 1500, 1435, 60],
    kafka: [47, 29, 1100, 1069, 42], lisa: [50, 18, 1163, 1244, 85], 'lisa-2': [50, 34, 787, 1400, 85], makima: [49, 9, 514, 857, 97], mavuika: [43, 45, 1280, 1201, 42], mitsuri: [50, 13, 840, 1200, 97],
    nami: [48, 11, 716, 1200, 100], navia: [56, 31, 1500, 1374, 65], ningguang: [56, 18, 1403, 947, 75], 'ningguang-2': [50, 25, 787, 1400, 90], raiden: [48, 25, 1434, 1438, 70], 'raiden-2': [51, 33, 675, 1200, 100],
    robin: [42, 11, 588, 1055, 100], rosaria: [49, 22, 1377, 1271, 75], ruanmei: [52, 38, 1473, 1500, 60], shenhe: [54, 27, 1500, 1299, 65], 'shenhe-2': [57, 26, 787, 1400, 100], tifa: [50, 10, 510, 1200, 97],
    xilonen: [52, 19, 1443, 1045, 80], yae: [52, 19, 1354, 1269, 75], 'yae-2': [53, 28, 675, 1200, 90], yelan: [48, 30, 1186, 1172, 70], yor: [68, 12, 853, 1066, 95],
  };
  // what each one does around the studio: the short line on her name plate
  const ROLES = {
    /*nzr*/ 'nk-rapi': 'Trưởng nhóm quay', 'nk-rapiredhood': 'Đạo diễn hành động', 'nk-anis': 'Chuyên gia trốn việc', 'nk-anissparklingsummer': 'Quay phim mùa hè', 'nk-helm': 'Thuyền trưởng phát hành', 'nk-privaty': 'Giám sát kỷ luật', 'nk-scarlet': 'Kiếm khách dựng phim', 'nk-modernia': 'Khán giả đầu tiên', 'nk-redhood': 'Phụ trách nhạc nền', 'nk-crown': 'Quốc vương trường quay', 'nk-dorothy': 'Giám đốc chất lượng', 'nk-noir': 'Trợ lý hậu trường', 'nk-blanc': 'MC khuấy động', 'nk-viper': 'Chuyên gia giật tít', 'nk-sugar': 'Tài xế giao phim', 'nk-mihara': 'Biên kịch đêm khuya', 'nk-yuni': 'Kiểm duyệt khó tính', 'nk-ludmilla': 'Nữ hoàng trường quay', 'nk-maiden': 'Dựng phim thầm lặng', 'nk-guillotine': 'Phù thủy kỹ xảo', 'nk-rosanna': 'Bà trùm nội dung', 'nk-sakura': 'Cố vấn lịch đăng', 'nk-mary': 'Bác sĩ của kênh', 'nk-pepper': 'Y tá tinh thần', 'nk-marciana': 'Giảng viên kịch bản', 'nk-naga': 'Biên tập viên kèm cặp', 'nk-tia': 'Thực tập sinh hậu đậu', 'nk-elegg': 'Streamer của studio', 'nk-d': 'Sát thủ cắt cảnh', 'nk-quency': 'Chuyên gia thoát hiểm', 'nk-bay': 'Đội trưởng cổ vũ', 'nk-ade': 'Quản gia trường quay', 'nk-emma': 'Chăm sóc đoàn phim', 'nk-eunhwa': 'Chỉ huy tiến độ', 'nk-diesel': 'Trưởng tàu phát hành', 'nk-brid': 'Kỹ sư lịch trình', 'nk-folkwang': 'Huấn luyện viên kênh', 'nk-yulha': 'Trưởng phòng tăng ca', 'nk-volume': 'DJ phòng thu', 'nk-maxwell': 'Kỹ sư thiết bị', 'nk-julia': 'Nhạc sĩ phim', 'nk-harran': 'Thần chết bản nháp', 'nk-isabel': 'Fan cứng số một', 'nk-rupee': 'Stylist của kênh', 'nk-yan': 'Thủ quỹ studio', 'nk-dolla': 'Giám đốc thương vụ', 'nk-cinderella': 'Giám đốc thẩm mỹ', 'nk-grave': 'Thợ máy lưu trữ', 'nk-rouge': 'Nhà chia bài may mắn', 'nk-rapunzel': 'Nữ tu cầu view', 'nk-moran': 'Người giữ lời hứa', 'nk-guilty': 'Khuân vác thiết bị', 'nk-crow': 'Kẻ phá cách', 'nk-frima': 'Trực ca ngủ gật', 'nk-poli': 'Cảnh sát bản quyền', 'nk-miranda': 'Phụ trách cộng đồng', 'nk-soda': 'Hầu gái hậu cần', 'nk-papillon': 'Ngôi sao trước ống kính', 'nk-phantom': 'Siêu trộm lượt xem', 'nk-mana': 'Nhà phân tích số liệu', 'nk-trina': 'Người chăm vườn kênh', 'nk-flora': 'Trang trí bối cảnh', 'nk-leona': 'Quay phim động vật', 'nk-milk': 'Vệ sĩ bình luận', 'nk-tove': 'Phụ trách đạo cụ', 'nk-delta': 'Trinh sát xu hướng', 'nk-aria': 'Giọng ca chủ đề', nicole: 'Lo sổ sách kênh', pulchra: 'Lính đánh thuê hạn chót',
    /*alr*/ 'al-taihou': 'Chiều chuộng khán giả', 'al-atago': 'Chị cả trường quay', 'al-takao': 'Giữ nề nếp lịch đăng', 'al-bremerton': 'Tạo dáng thumbnail', 'al-stlouis': 'Lái xe sự kiện', 'al-sirius': 'Hầu gái bản dựng', 'al-formidable': 'Quý cô kịch bản', 'al-newjersey': 'Ngôi sao số một', 'al-shinano': 'Mơ ra ý tưởng', 'al-prinzeugen': 'Trêu chọc thuật toán', 'al-baltimore': 'Đội trưởng hậu kỳ', 'al-musashi': 'Bảo trợ cả studio', 'al-implacable': 'Nhắc nhở nhẹ nhàng', 'al-agir': 'Nữ vương hạn chót', 'al-bismarck': 'Chỉ huy kế hoạch', 'al-friedrichdergrosse': 'Soạn nhạc nền', 'al-grafzeppelin': 'Phê bình khó tính', 'al-enterprise': 'Mũi nhọn xuất bản', 'al-hood': 'Giữ sự thanh lịch', 'al-illustrious': 'Chúc phúc cho kênh', 'al-kashino': 'Chở tài nguyên', 'al-noshiro': 'Xếp lịch gọn gàng', 'al-azuma': 'Soát lỗi cuối cùng', 'al-chikuma': 'Chia bài may mắn', 'al-unzen': 'Chọn cảnh quay', 'al-kearsarge': 'Phân tích số liệu', 'al-brest': 'Giữ nhịp thư thả', 'al-marcopolo': 'Mở rộng thị trường', 'al-littorio': 'Nâng ly ăn mừng', 'al-dukeofyork': 'Đạo diễn sân khấu', 'al-roon': 'Canh giữ lượt xem', 'al-jeanbart': 'Nói ít làm nhiều', 'al-richelieu': 'Dẫn dắt đội hình', 'al-yorktownii': 'Hồi sinh kênh cũ', 'al-alabama': 'Làm việc lặng lẽ', 'al-biloxi': 'Hộ tống ra mắt', 'al-cheshire': 'Khuấy động sân khấu', 'al-amagi': 'Quân sư chiến lược', 'al-akagi': 'Giữ chân khán giả', 'al-kaga': 'Rèn chất lượng', 'al-hakuryuu': 'Thách đấu bảng xếp hạng', 'al-shimanto': 'Pha trà chờ duyệt', 'al-regensburg': 'Canh kho lượt xem', 'al-owari': 'Dẫn lễ trao giải', 'al-belfast': 'Trưởng hầu gái', 'al-pola': 'Thần tượng bãi biển', 'al-vittorioveneto': 'Chỉ huy hạm đội', 'al-drake': 'Săn kho báu', 'al-tosa': 'Luyện chất lượng',
    feixiao: 'Săn xu hướng', topaz: 'Tính lời lỗ', lingsha: 'Điều hương cho kịch bản', cerydra: 'Bày binh bố trận', hysilens: 'Lồng nhạc nền', serval: 'Chỉnh âm thanh', natasha: 'Chữa lỗi bản dựng', yukong: 'Điều phối lịch đăng', dahlia: 'Giữ nhịp câu chuyện', miyabi: 'Cắt dựng một đường', yanagi: 'Thư ký trường quay', evelyn: 'Quản lý lịch trình', astra: 'Ngôi sao mở màn', jane: 'Điều tra thuật toán', zhuyuan: 'Kiểm tra chất lượng', rina: 'Chăm trường quay', burnice: 'Đốt nóng thumbnail', yixuan: 'Cố vấn kịch bản', caesar: 'Chắn lỗi cho cả đội', trigger: 'Canh đúng thời điểm', yinlin: 'Giật dây xu hướng', changli: 'Quân sư nội dung', camellya: 'Ươm ý tưởng', carlotta: 'Giám tuyển hình ảnh', cantarella: 'Pha chế cảm xúc', shorekeeper: 'Canh giữ kênh', phrolova: 'Soạn nhạc kết', augusta: 'Dẫn đầu đội hình', chiori: 'May đo khung hình', emilie: 'Điều chế mở đầu', skirk: 'Cắt bỏ phần thừa', sara: 'Thi hành lịch đăng', escoffier: 'Bếp trưởng trình bày', lauma: 'Dẫn lối ý tưởng',
    raiden: 'Giữ lịch đăng', rosaria: 'Trực ca đêm', yae: 'Biên tập kịch bản', shenhe: 'Canh hàng đợi', eula: 'Đội trưởng dựng phim', yelan: 'Săn tin và nguồn', clorinde: 'Chốt tiêu đề',
    arlecchino: 'Quản lý hạn chót', navia: 'Chủ trì ra mắt', dehya: 'Lo việc khó', mavuika: 'Đốt bảng xếp hạng', xilonen: 'Thợ rèn bản dựng', jingliu: 'Xuất bản đêm trăng', acheron: 'Một nhát là xong',
    tifa: 'Đấm bay thuật toán', '2b': 'Đặc vụ xuất bản', lisa: 'Thủ thư tư liệu', ningguang: 'Tính sổ doanh thu', jean: 'Đội trưởng tiến độ', beidou: 'Thuyền trưởng ra khơi', candace: 'Hộ vệ của kênh',
    jade: 'Định giá lượt xem', ruanmei: 'Thử nghiệm ý tưởng', aglaea: 'Dệt chuyện sợi vàng', yor: 'Xử lý kịch bản', albedo: 'Tổng quản studio', makima: 'Chỉ huy sản xuất', aerith: 'Ươm mầm ý tưởng',
    mitsuri: 'Cổ vũ kênh mới', kafka: 'Thì thầm kịch bản', blackswan: 'Giữ ký ức khán giả', himeko: 'Pha cà phê, dẫn tàu', hancock: 'Nữ hoàng triệu view', robin: 'Đọc hết mọi nguồn', nami: 'Hoa tiêu lượt xem',
  };
  const T = '/static/art/thumb/';  // small pictures for the picker's cards (made from the big ones, cut around the face)
  const thumbOf = (m) => (document.documentElement.dataset.show === 'funny' ? window.VFFunny.of(m.id) : window.VFOwnMedia?.('nhanvat') ? srcOf(m) : m.src || `${T}${m.id}.webp`);  // a picture the owner added from a link has no small copy
  let turn = (() => { try { return localStorage.getItem('vf-waifu') ? Math.floor(Math.random() * 6) : 0; } catch { return 0; } })();
  addEventListener('hashchange', () => { turn++; });
  const look = (m) => {
    const alts = ALTS[m.id] || [], i = turn % (alts.length + 1);
    if (document.documentElement.dataset.show === 'funny') return { src: window.VFFunny.of(m.id + (i || '')), cut: false, fx: false, wide: false };   // the funny look: a funny picture, a new one each page as the others
    return i ? { src: `${W}${alts[i - 1]}.webp`, cut: false, fx: false, wide: false } : { src: srcOf(m), cut: m.cut, fx: m.fx, wide: m.wide };
  };
  // The "funny" look (show level in studio.js): every picture of a character becomes a funny anime reaction from art/funny
  // (from Tenor), always the same one for the same character.
  const FUNNY_N = 78;   // still pictures (one frame of each reaction GIF), so the funny look stays calm
  const funnyOn = () => document.documentElement.dataset.show === 'funny';
  // the owner's library for this look (the portal's "Kho hình theo theme": window.VFMedia), else the pictures that come with the app
  const hashOf = (key) => { let h = 7; for (const ch of String(key)) h = (h * 31 + ch.charCodeAt(0)) >>> 0; return h; };
  const funnyOf = (key) => {
    const own = (window.VFMedia?.list('funny', 'anh') || []).filter((x) => x.kind !== 'clip');
    return own.length ? own[hashOf(key) % own.length].src : `/static/art/funny/f${String((hashOf(key) % FUNNY_N) + 1).padStart(2, '0')}.webp`;
  };
  window.VFFunny = { on: funnyOn, of: funnyOf };
  // The funny pictures are small (reaction screenshots, a few hundred pixels): stretched over a big frame they break up.
  // One that would be blown up more than 1.8 times is shown whole instead, over a blurred copy of itself that fills the frame.
  function fitSmall(img) {
    if (!funnyOn() || img.classList.contains('mx-photo') || img.closest('.md-pk, .md-card, .md-view, .av-pick, .wf-grid, .md-like-bar')) return;
    const nw = img.naturalWidth, nh = img.naturalHeight, cw = img.clientWidth, ch = img.clientHeight;
    if (!nw || !nh || !cw || !ch || Math.max(cw / nw, ch / nh) < 1.8) return;
    // only a picture that fills a frame of its own: a small face (an avatar, the dot beside a heading) is left as it is,
    // else it was laid absolute over the page with a blurred copy covering whatever is around it
    const frame = img.parentElement;
    if (cw < 140 || ch < 100 || img.matches('.sp-dot, .av, [class*="ava"], summary img') || !frame || getComputedStyle(frame).position === 'static') return;
    // at most 1.5 times its own size, in the middle of the frame
    const k = Math.min(cw / nw, ch / nh, 1.5), w = Math.round(nw * k), h = Math.round(nh * k);
    const set = (p, v) => img.style.setProperty(p, v, 'important');
    set('object-fit', 'contain'); set('width', `${w}px`); set('height', `${h}px`); set('left', `${Math.round((cw - w) / 2)}px`); set('top', `${Math.round((ch - h) / 2)}px`);
    img.classList.add('fz-small');
    if (img.previousElementSibling?.classList.contains('fz-bg')) return;
    const bg = document.createElement('i');
    bg.className = 'fz-bg'; bg.setAttribute('aria-hidden', 'true');
    bg.style.backgroundImage = `url("${(img.currentSrc || img.src).replace(/"/g, '%22')}")`;
    img.before(bg);
  }
  document.addEventListener('load', (ev) => { const t = ev.target; if (t?.tagName === 'IMG' && /\/static\/art\/funny\//.test(t.getAttribute('src') || '')) fitSmall(t); }, true);
  const gifOf = (m) => {
    if (funnyOn()) return '';
    const look = document.documentElement.dataset.show, own = (window.VFMedia?.own?.(look === 'calm' ? 'calm' : 'full', 'gif')?.items || []).filter((x) => x.kind !== 'clip');
    if (own.length) return own[hashOf(m.id) % own.length].src;   // the owner chose this look's moving pictures
    return m.gif ? `${G}${m.gif}.webp` : m.kind === 'gif' ? m.src : '';
  };
  const LINES = ['Hôm nay mình làm gì đây?', 'Một video nữa nhé, đạo diễn ♡', 'Mình sẵn sàng rồi!', 'Lên sóng thôi!'];
  let custom = [];  // the owner's own pictures, from the portal (vf/<uid>/art)
  const all = () => [...custom, ...BUILT];
  const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const KEY = 'vf-waifu';
  const current = () => { const l = all(), first = l.find((m) => m.id === 'nk-helm') || l[0]; try { return l.find((m) => m.id === localStorage.getItem(KEY)) || first; } catch { return first; } };
  // the owner's library ("Kho hình theo theme"): a list of the day's look for a place, or null to use what comes with the app
  const lookNow = () => { const s = document.documentElement.dataset.show; return s === 'funny' || s === 'calm' ? s : 'full'; };
  const ownMedia = (slot) => { const l = (window.VFMedia?.own?.(lookNow(), slot)?.items || []).filter((x) => x && x.src); return l.length ? l : null; };
  window.VFOwnMedia = ownMedia;
  const srcOf = (m) => {
    if (funnyOn()) return funnyOf(m.id);
    const own = ownMedia('nhanvat')?.filter((x) => x.kind !== 'clip');   // the owner's character pictures replace the cast's, one per character
    return own?.length ? own[hashOf(m.id) % own.length].src : m.src || `${W}${m.id}.webp`;
  };
  const pick = (id) => { const was = current().id; try { localStorage.setItem(KEY, id); } catch {} paint(); if (id !== was) dispatchEvent(new CustomEvent('vf-muse-picked', { detail: id })); };
  const step = (d) => { const l = pickList(current()), i = l.indexOf(current()); pick(l[(i + d + l.length) % l.length].id); };   // ‹ › skip a picture already passed
  const R = () => window.VF_REMOTE;
  const owner = () => !!R()?.uid?.() && R().role?.() === 'owner';

  function figure(m, cls = '') {
    return `<figure class="wf-muse ${m.cut ? 'cut' : 'framed'} ${cls}" style="--muse:${m.color}"><img src="${esc(srcOf(m))}" alt="${esc(m.name)}${m.series ? ` (${esc(m.series)})` : ''}" decoding="async"></figure>`;
  }

  // ---------------------------------------------------------------- the overview's cover: a key visual
  // A still, cinematic splash like a game's character screen: she stands large on the right, rim-lit in her
  // colour, her name in giant outline letters behind her, two slashes of colour, a HUD frame; the words sit on
  // the dark left side where they stay readable. Nothing moves.
  // wide art (a landscape scene) is also the backdrop of every page
  function backdrop(v = look(current())) {
    const f = FOCUS[v.src.startsWith(W) ? v.src.slice(W.length, -5) : ''] || [50, 18, 0, 0, 85];
    const wide = !v.cut && f[2] > 0 && f[2] / f[3] >= 1.25, el = document.documentElement;
    if (wide) { el.style.setProperty('--bg-art', `url("${v.src}")`); el.style.setProperty('--bg-pos', `${f[0]}% ${f[1]}%`); }
    el.dataset.bgart = wide ? 'wide' : '';
    // the opening screen of the portal (portal/splash.html) shows her before this file has come
    try { const m = current(); if (v.src.startsWith('/static/art/')) localStorage.setItem('vf-splash', JSON.stringify({ s: v.src, c: m.color, x: f[0], y: f[1], k: v.cut ? 1 : 0, n: m.jp || m.name, g: m.gif || '', p: Object.keys(GIFS) })); } catch {}
    return wide;
  }
  function hero(hub = false) {
    const m = current(), v = look(m), l = all(), no = String(l.indexOf(m) + 1).padStart(2, '0');
    const f = FOCUS[v.src.startsWith(W) ? v.src.slice(W.length, -5) : ''] || [50, 18, 0, 0, 85];
    const art = v.src.replace(/['"()\\\s]/g, (c) => '%' + c.charCodeAt(0).toString(16).padStart(2, '0'));
    const big = esc(m.jp || m.name), role = ROLES[m.id] || 'Bạn đồng hành';
    const full = backdrop(v) ? `full ${f[0] < 45 ? 'flip' : ''}` : '';
    // a cut-out stands out of the banner (class "pop"): the background is clipped in its own box, she is not; the title
    // is drawn twice at the same place, its first line under her and its second line over her
    const pop = !!v.cut;
    const now = new Date(), wk = (() => { const d = new Date(Date.UTC(now.getFullYear(), now.getMonth(), now.getDate())); d.setUTCDate(d.getUTCDate() + 4 - (d.getUTCDay() || 7)); return Math.ceil(((d - Date.UTC(d.getUTCFullYear(), 0, 1)) / 864e5 + 1) / 7); })();
    const issue = `No.${wk}・${String(now.getDate()).padStart(2, '0')}.${String(now.getMonth() + 1).padStart(2, '0')}（${'日月火水木金土'[now.getDay()]}）`;
    const acts = `${hub && window.VF_HUB?.cta ? window.VF_HUB.cta() : `<a class="btn primary kv-cta" href="${hub ? '#/hub/new' : '#/c/new/settings'}">✚ Tạo kênh mới</a>`}<a class="btn" href="${hub ? '#/hub/queue' : '#/queue'}">Hàng đợi ▸</a><button type="button" class="btn" data-tour-replay>？</button>`;
    const copy = (back) => `<div class="kv-copy ${back ? 'kv-back' : pop ? 'kv-front' : ''}" ${back ? 'aria-hidden="true" inert' : ''}>
        <span class="kv-tag"><b lang="ja">本日の撮影</b> KHẮM STUDIO</span>
        <h1${back ? '' : ' id="kv-title"'}><span class="kv-l1">Hôm nay mình</span><br><span class="kv-l2"><em>quay gì đây</em>?</span></h1>
        <div class="kv-actions">${back ? acts.replace(/\s(id|href|data-[\w-]+)="[^"]*"/g, '').replace(/\sdata-[\w-]+(?=[\s>])/g, '') : acts}</div>
      </div>`;
    const bg = `<div class="kv-bleed" aria-hidden="true"></div>
      <div class="kv-deco" aria-hidden="true"><i class="kv-sl kv-sl-1"></i><i class="kv-sl kv-sl-2"></i><b class="kv-kana" lang="ja">${big}</b><span class="kv-tate" lang="ja">${big}</span></div>`;
    const tone = '<div class="kv-tone" aria-hidden="true"></div>';
    const tape = '<div class="kv-tape" aria-hidden="true"><span>KHẮM STUDIO ✦ 本日の撮影 ✦ ON AIR ✦ ROLL CAMERA ✦ ライト・カメラ・アクション ✦ KHẮM STUDIO ✦ 本日の撮影 ✦ ON AIR ✦ ROLL CAMERA ✦ ライト・カメラ・アクション ✦ KHẮM STUDIO ✦ 本日の撮影 ✦ ON AIR ✦ ROLL CAMERA ✦ ライト・カメラ・アクション ✦ KHẮM STUDIO ✦ 本日の撮影 ✦ ON AIR ✦ ROLL CAMERA ✦ ライト・カメラ・アクション ✦ </span></div>';
    const fig = `<figure class="kv-fig"><img src="${esc(v.src)}" alt="${esc(m.name)}${m.series ? ` (${esc(m.series)})` : ''}" decoding="async"></figure>`;
    return `<section class="kv kv2 ${v.cut ? 'cut' : 'framed'} ${pop ? 'pop' : ''} ${v.wide ? 'wide' : ''} ${v.fx ? 'fx' : ''} ${full}" style="--muse:${m.color};--muse-ink:${inkOn(m.color)};--fx:${f[0]}%;--fy:${f[1]}%;--fyn:${f[1] / 100};--z:${(100 / f[4]).toFixed(2)};${f[2] ? `--nw:${f[2]}px;--nh:${f[3]}px;--ar:${(f[3] / f[2]).toFixed(3)};` : ''}--art:url('${esc(art)}')" aria-labelledby="kv-title" data-hub="${hub ? 1 : ''}">
      ${pop ? `<div class="kv-clip">${bg}${tone}${tape}</div>${copy(true)}${fig}${copy(false)}` : `${bg}${fig}${tone}${copy(false)}${tape}`}
      <span class="kv-issue" aria-hidden="true">${issue}<b lang="ja">本日発売</b></span>
      <div class="kv-card" aria-hidden="true"><span class="kv-rank"><b>No.${no}</b><i>${esc(m.series || '')}${m.series ? ' · ' : ''}${esc(role)}</i></span><strong>${esc(m.name)}</strong>${m.line ? `<small class="kv-quote">「${esc(m.line)}」</small>` : ''}</div>
      <div class="kv-switch" role="group" aria-label="Nhân vật đồng hành"><button type="button" class="wf-prev" aria-label="Nhân vật trước" title="Nhân vật trước">‹</button><button type="button" class="wf-pick" aria-label="Đổi nhân vật: mở bảng chọn" title="Đổi nhân vật: mở bảng chọn"><span aria-hidden="true">✦</span><span class="kv-lbl">Đổi nhân vật</span></button><button type="button" class="wf-next" aria-label="Nhân vật sau" title="Nhân vật sau">›</button></div>
    </section>`;
  }
  function brand() {
    return `<div class="brand wf-brand"><span class="logo logo-pic" aria-hidden="true"><img src="/static/art/logo.png" alt=""></span><div>Khắm Studio<small>ĐẠO DIỄN KHÔNG LƯƠNG</small></div></div>`;
  }
  function sideCard() {
    const m = current();
    return `<button type="button" class="wf-card" style="--muse:${m.color}" aria-label="Đổi nhân vật đồng hành (${esc(m.name)})">${figure(m, 'mini')}<span class="wf-card-info"><span class="wf-stars" aria-hidden="true">★★★★★</span><strong>${esc(m.name)}</strong><small>${esc(m.series)}</small></span></button>`;
  }

  // ---------------------------------------------------------------- picker (and the owner's "add from a link")
  function dialog() {
    let d = document.getElementById('wf-picker');
    if (!d) {
      d = document.createElement('dialog'); d.id = 'wf-picker'; d.className = 'wf-picker';
      document.body.append(d);
      d.addEventListener('close', () => { if (choosing) { const f = choosing; choosing = null; f(null); } });
      d.addEventListener('click', (ev) => {
        const del = ev.target.closest('[data-wf-del]');
        if (del) { ev.stopPropagation(); return remove(del.dataset.wfDel); }
        if (ev.target.closest('[data-wf-add]')) return importer();
        if (ev.target.closest('[data-wf-back]')) return picker();
        const b = ev.target.closest('[data-wf]');
        if (b) { if (choosing) { const f = choosing; choosing = null; f(b.dataset.wf); } else pick(b.dataset.wf); d.close(); return; }
        if (ev.target === d || ev.target.closest('[data-close]')) d.close();
      });
    }
    return d;
  }
  let choosing = null;  // set while the picker chooses for a channel or a machine: (id | null) => void
  // the picker shows each picture once: in the funny look (78 reaction pictures for every character) or with the
  // owner's own character pictures, many characters wear the same one, and the list was the same picture again and again
  function pickList(cur) {
    const seen = new Set([thumbOf(cur)]);
    return all().filter((m) => { if (m.id === cur.id || m.id.startsWith('c_')) return true; const t = thumbOf(m); if (seen.has(t)) return false; seen.add(t); return true; });
  }
  function picker(opt) {
    const d = dialog(), ask = opt && typeof opt.done === 'function' ? opt : null, cur = (ask?.cur && all().find((m) => m.id === ask.cur)) || current();
    if (choosing && !ask) { const f = choosing; choosing = null; f(null); }
    choosing = ask ? ask.done : null;
    d.innerHTML = `<div class="wf-picker-head"><div><span class="mg-eyebrow">GACHA · 推しを選んで</span><h2>Chọn nhân vật đồng hành</h2></div><button type="button" class="btn icon-only" data-close aria-label="Đóng">×</button></div>
      <div class="wf-grid">${owner() ? '<button type="button" class="wf-add" data-wf-add><span>＋</span><strong>Thêm từ link</strong><small>ảnh hoặc GIF</small></button>' : ''}
      ${pickList(cur).map((m, i) => `<button type="button" data-wf="${esc(m.id)}" aria-pressed="${m.id === cur.id}" style="--muse:${m.color}"><img src="${esc(thumbOf(m))}" alt="" width="270" height="360" loading="lazy" decoding="async">${gifOf(m) ? '<em class="wf-gif">GIF</em>' : ''}<b class="wf-rar" aria-hidden="true">★★★★★<i>${String(i + 1).padStart(2, '0')}</i></b>${m.id === cur.id ? '<em class="wf-on">✓ Đang chọn</em>' : ''}<span><strong>${esc(m.name)}</strong><small>${esc(m.series)}</small></span>${m.own && owner() ? `<i data-wf-del="${esc(m.id.slice(2))}" role="button" aria-label="Xoá ${esc(m.name)}" title="Xoá ảnh này">×</i>` : ''}</button>`).join('')}</div>`;
    if (!d.open) d.showModal();
    d.querySelector('.wf-grid > [aria-pressed="true"]')?.scrollIntoView({ block: 'center' });
  }
  async function remove(id) {
    const m = custom.find((x) => x.id === 'c_' + id);
    if (!m || !(await confirmInline(`Xoá ảnh "${m.name}" khỏi studio?`))) return;
    try { await R().fn('artDelete', { id }); await loadCustom(); picker(); } catch (e) { alertInline(e.message); }
  }
  const confirmInline = async (t) => (window.vfDialog ? window.vfDialog(esc(t), 'Xoá', true) : window.confirm(t));
  const alertInline = (t) => { const n = document.querySelector('#wf-picker .wf-err'); if (n) n.textContent = t; else window.alert(t); };

  // The owner pastes a link: the server fetches the picture, this page finds the character in it (skin, faces,
  // detail, colour; upper part favoured) and proposes a 3:4 frame that can be dragged and zoomed. A picture with a
  // transparent background is kept whole (it stands free); a GIF is kept as it is, so it still moves.
  function importer() {
    const d = dialog();
    d.innerHTML = `<div class="wf-picker-head"><div><span class="mg-eyebrow">新キャラ · THÊM NHÂN VẬT</span><h2>Thêm ảnh từ link</h2></div><button type="button" class="btn icon-only" data-close aria-label="Đóng">×</button></div>
      <div class="wf-import">
        <div class="wf-url"><input id="wf-url" type="url" placeholder="Dán link ảnh (.jpg .png .webp .gif): chuột phải vào ảnh → Sao chép địa chỉ hình ảnh"><button type="button" class="btn primary" id="wf-load">Tải ảnh</button></div>
        <p class="wf-err" role="alert"></p>
        <div class="wf-work" hidden>
          <div class="wf-stagebox"><canvas id="wf-canvas"></canvas><div class="wf-crop" id="wf-crop"><span>kéo để chỉnh</span></div></div>
          <div class="wf-form">
            <p class="wf-found" id="wf-found"></p>
            <label>Phóng to / thu nhỏ khung<input id="wf-zoom" type="range" min="35" max="100" value="100"></label>
            <label>Tên nhân vật<input id="wf-name" placeholder="Vd: Yor Forger"></label>
            <label>Bộ truyện / game<input id="wf-series" placeholder="Vd: SPY×FAMILY"></label>
            <label>Nguồn (ghi ở cuối trang)<input id="wf-source" type="url"></label>
            <label class="check"><input type="checkbox" id="wf-cut"> Nền trong suốt: đứng tự do, không cắt khung</label>
            <div class="wf-actions"><button type="button" class="btn" data-wf-back>‹ Quay lại</button><button type="button" class="btn primary" id="wf-save">Lưu vào studio</button></div>
          </div>
        </div>
      </div>`;
    if (!d.open) d.showModal();
    const $ = (s) => d.querySelector(s), err = $('.wf-err');
    let img = null, type = '', crop = null, base = null, color = '#ff4fa3';
    const canvas = $('#wf-canvas'), box = $('#wf-crop');
    const draw = () => {
      const k = canvas.clientWidth / img.width;
      if ($('#wf-cut').checked || type === 'image/gif') { box.hidden = true; return; }
      box.hidden = false;
      Object.assign(box.style, { left: `${crop.x * k}px`, top: `${crop.y * k}px`, width: `${crop.w * k}px`, height: `${crop.h * k}px` });
    };
    const clamp = () => { crop.x = Math.max(0, Math.min(img.width - crop.w, crop.x)); crop.y = Math.max(0, Math.min(img.height - crop.h, crop.y)); };
    $('#wf-load').onclick = async () => {
      err.textContent = ''; const url = $('#wf-url').value.trim();
      if (!/^https?:\/\//.test(url)) { err.textContent = 'Dán một link bắt đầu bằng http:// hoặc https://'; return; }
      $('#wf-load').disabled = true; $('#wf-load').textContent = 'Đang tải…';
      try {
        const r = await R().fn('artFetch', { url });
        type = r.type;
        img = await new Promise((ok, no) => { const i = new Image(); i.onload = () => ok(i); i.onerror = () => no(new Error('Trình duyệt không đọc được ảnh này.')); i.src = `data:${r.type};base64,${r.data}`; });
        img._data = r.data;
        canvas.width = img.width; canvas.height = img.height; canvas.getContext('2d').drawImage(img, 0, 0);
        const found = analyse(img);
        crop = found.crop; base = { ...crop }; color = found.color;
        $('#wf-cut').checked = found.alpha;
        $('#wf-source').value = url;
        $('#wf-found').innerHTML = type === 'image/gif' ? '🎞️ Ảnh GIF: giữ nguyên chuyển động, không cắt khung.' : found.alpha ? '✦ Ảnh nền trong suốt: nhân vật sẽ đứng tự do trên trang.' : `✦ Đã tìm vùng có nhân vật (khung vàng). Kéo khung hoặc phóng to / thu nhỏ để chỉnh.`;
        $('.wf-work').hidden = false; $('#wf-zoom').value = 100;
        requestAnimationFrame(draw);
      } catch (e) { err.textContent = e.message; } finally { $('#wf-load').disabled = false; $('#wf-load').textContent = 'Tải ảnh'; }
    };
    $('#wf-cut').onchange = draw;
    $('#wf-zoom').oninput = (ev) => { const f = ev.target.value / 100, cx = crop.x + crop.w / 2, cy = crop.y + crop.h / 2; crop.w = base.w * f; crop.h = base.h * f; crop.x = cx - crop.w / 2; crop.y = cy - crop.h / 2; clamp(); draw(); };
    box.onpointerdown = (ev) => {
      ev.preventDefault(); box.setPointerCapture(ev.pointerId);
      const k = canvas.clientWidth / img.width, sx = ev.clientX, sy = ev.clientY, ox = crop.x, oy = crop.y;
      box.onpointermove = (e) => { crop.x = ox + (e.clientX - sx) / k; crop.y = oy + (e.clientY - sy) / k; clamp(); draw(); };
      box.onpointerup = () => { box.onpointermove = null; };
    };
    $('#wf-save').onclick = async () => {
      err.textContent = ''; const name = $('#wf-name').value.trim();
      if (!img) return; if (!name) { err.textContent = 'Đặt tên nhân vật.'; $('#wf-name').focus(); return; }
      $('#wf-save').disabled = true; $('#wf-save').textContent = 'Đang lưu…';
      try {
        let data, kind;
        if (type === 'image/gif') { data = img._data; kind = 'gif'; }
        else {
          const cut = $('#wf-cut').checked, src = cut ? alphaBox(img) : crop;
          const scale = Math.min(1, 1400 / src.h), out = document.createElement('canvas');
          out.width = Math.round(src.w * scale); out.height = Math.round(src.h * scale);
          const g = out.getContext('2d'); g.imageSmoothingQuality = 'high'; g.drawImage(img, src.x, src.y, src.w, src.h, 0, 0, out.width, out.height);
          const blob = await new Promise((ok) => out.toBlob(ok, 'image/webp', 0.9));
          data = await new Promise((ok) => { const fr = new FileReader(); fr.onload = () => ok(String(fr.result).split(',')[1]); fr.readAsDataURL(blob); });
          kind = 'webp';
        }
        const r = await R().fn('artSave', { name, series: $('#wf-series').value.trim(), source: $('#wf-source').value.trim(), color, cut: type === 'image/gif' ? false : $('#wf-cut').checked, kind, data });
        await loadCustom(); pick('c_' + r.id); picker();
      } catch (e) { err.textContent = e.message; } finally { const b = $('#wf-save'); if (b) { b.disabled = false; b.textContent = 'Lưu vào studio'; } }
    };
  }
  // where the character is: a small copy scored for skin, detail (edges) and colour, the upper part weighted
  // more (faces); the best 3:4 window by how much of that it holds against how big it is
  function analyse(img) {
    const w = Math.min(180, img.width), h = Math.max(1, Math.round(img.height * w / img.width));
    const c = document.createElement('canvas'); c.width = w; c.height = h;
    const g = c.getContext('2d', { willReadFrequently: true }); g.drawImage(img, 0, 0, w, h);
    const px = g.getImageData(0, 0, w, h).data, score = new Float32Array(w * h), luma = new Float32Array(w * h);
    let alpha = false, hueX = 0, hueY = 0, hueN = 0;
    for (let i = 0; i < w * h; i++) { const r = px[i * 4], gg = px[i * 4 + 1], b = px[i * 4 + 2]; luma[i] = 0.3 * r + 0.59 * gg + 0.11 * b; if (px[i * 4 + 3] < 245) alpha = true; }
    for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
      const i = y * w + x, r = px[i * 4], gg = px[i * 4 + 1], b = px[i * 4 + 2], a = px[i * 4 + 3];
      if (a < 20) continue;
      const mx = Math.max(r, gg, b), mn = Math.min(r, gg, b), sat = mx ? (mx - mn) / mx : 0;
      const skin = r > 95 && gg > 40 && b > 20 && r > gg && r > b && r - gg > 15 && mx - mn > 15 ? 1 : 0;
      const edge = (x + 1 < w ? Math.abs(luma[i] - luma[i + 1]) : 0) + (y + 1 < h ? Math.abs(luma[i] - luma[i + w]) : 0);
      score[i] = (skin * 2.2 + sat * 0.6 + Math.min(edge, 80) / 40) * (1.25 - 0.5 * y / h);
      if (sat > 0.45 && mx > 90 && !skin) { const hh = hue(r, gg, b); hueX += Math.cos(hh); hueY += Math.sin(hh); hueN++; }
    }
    const I = new Float64Array((w + 1) * (h + 1));
    for (let y = 1; y <= h; y++) for (let x = 1; x <= w; x++) I[y * (w + 1) + x] = score[(y - 1) * w + x - 1] + I[(y - 1) * (w + 1) + x] + I[y * (w + 1) + x - 1] - I[(y - 1) * (w + 1) + x - 1];
    const sum = (x, y, cw, ch) => I[(y + ch) * (w + 1) + x + cw] - I[y * (w + 1) + x + cw] - I[(y + ch) * (w + 1) + x] + I[y * (w + 1) + x];
    const total = sum(0, 0, w, h) || 1;
    let best = null;
    const fullH = Math.min(h, w / 0.75);
    for (const s of [1, 0.9, 0.8, 0.7, 0.6, 0.5]) {
      const ch = Math.max(8, Math.floor(fullH * s)), cw = Math.max(6, Math.floor(ch * 0.75));
      for (let y = 0; y + ch <= h; y += 2) for (let x = 0; x + cw <= w; x += 2) {
        const v = sum(x, y, cw, ch) / total - 0.3 * (cw * ch) / (w * h);
        if (!best || v > best.v) best = { v, x, y, cw, ch };
      }
    }
    const k = img.width / w;
    const crop = { x: best.x * k, y: best.y * k, w: best.cw * k, h: best.ch * k };
    const hh = hueN ? Math.atan2(hueY, hueX) : 5.6;
    return { crop, alpha, color: hslHex(((hh * 180) / Math.PI + 360) % 360, 80, 60) };
  }
  function alphaBox(img) {  // the visible part of a transparent picture
    const c = document.createElement('canvas'); c.width = img.width; c.height = img.height;
    const g = c.getContext('2d', { willReadFrequently: true }); g.drawImage(img, 0, 0);
    const d = g.getImageData(0, 0, img.width, img.height).data;
    let x0 = img.width, y0 = img.height, x1 = 0, y1 = 0;
    for (let y = 0; y < img.height; y += 2) for (let x = 0; x < img.width; x += 2) if (d[(y * img.width + x) * 4 + 3] > 20) { if (x < x0) x0 = x; if (x > x1) x1 = x; if (y < y0) y0 = y; if (y > y1) y1 = y; }
    return x1 > x0 && y1 > y0 ? { x: x0, y: y0, w: x1 - x0 + 2, h: y1 - y0 + 2 } : { x: 0, y: 0, w: img.width, h: img.height };
  }
  const hue = (r, g, b) => { r /= 255; g /= 255; b /= 255; const mx = Math.max(r, g, b), mn = Math.min(r, g, b), d = mx - mn; if (!d) return 0; const h = mx === r ? ((g - b) / d) % 6 : mx === g ? (b - r) / d + 2 : (r - g) / d + 4; return (h * Math.PI) / 3; };
  const hslHex = (h, s, l) => { s /= 100; l /= 100; const k = (n) => (n + h / 30) % 12, a = s * Math.min(l, 1 - l), f = (n) => Math.round(255 * (l - a * Math.max(-1, Math.min(k(n) - 3, Math.min(9 - k(n), 1))))); return '#' + [f(0), f(8), f(4)].map((v) => v.toString(16).padStart(2, '0')).join(''); };

  async function loadCustom() {
    if (!R()?.uid?.()) return;
    try {
      const list = (await R().rest('GET', 'art')) || {};
      custom = Object.entries(list).filter(([, a]) => a && a.url).sort((a, b) => (b[1].at || 0) - (a[1].at || 0))
        .map(([id, a]) => ({ id: 'c_' + id, own: true, name: a.name, series: a.series || '', wiki: a.source || '', src: a.url, kind: /\.gif\?/.test(a.url) ? 'gif' : '', cut: !!a.cut, color: a.color || '#ff4fa3', line: LINES[id.charCodeAt(0) % LINES.length] }));
    } catch { /* not signed in yet, or no access */ }
    credits(); paint();
  }


  // ---------------------------------------------------------------- the guide
  // On pages that have one (making videos, a new channel), the chosen character walks you through each part:
  // a spotlight on the part, her picture (or GIF) beside it pointing, a bubble saying what it is for.
  // It runs by itself the first time; "？ Hướng dẫn" plays it again.
  const TOURS = {
    home: { when: '.kv', manual: true, steps: [   // only when asked (the ？ on the cover): the opening already greets a newcomer
      ['.mg-strip', 'Đây là bảng tin nhanh: bao nhiêu kênh, video nào đang làm, video nào <b>chờ bạn duyệt</b>. Bấm vào ô nào là tới đúng chỗ đó.'],
      ['.mg-chans', 'Các kênh của bạn. Bấm <b>✚ Tạo video</b> ngay trên thẻ kênh để mình bắt tay vào làm, hoặc bấm vào kênh để xem chi tiết.'],
      ['.mg-machs', 'Máy làm video: đang bật hay tắt, đang làm tới đâu đều hiện ở đây.'],
      ['#side a[href$="/queue"]', 'Hàng đợi: mọi video đang làm và đang chờ duyệt của tất cả các kênh.'],
      ['#bell-btn', 'Có video xong hay máy gặp chuyện, mình báo ở cái chuông này ♡'],
      ['.kv-cta[data-newvideo]', 'Muốn làm video mới thì bấm <b>✚ Tạo video</b> ở đây. Vậy là xong, quay thôi!'],
      ['.kv-cta:not([data-newvideo])', 'Muốn mở kênh mới thì bấm đây. Có kênh rồi là quay được ngay!'],
    ] },
    video: { when: '#nv-topics', steps: [
      ['#nv-topics', 'Gõ chủ đề ở đây, <b>mỗi dòng một video</b>. Để trống thì mình tự chọn chủ đề theo thiết lập kênh.'],
      ['#nv-auto', 'Muốn làm mấy video? Gõ số ở đây (khi bạn không gõ chủ đề).'],
      ['#nv-notes', 'Dặn riêng cho lần này: vd "tập này nói về Tết". Không bắt buộc đâu.'],
      ['#nv-go', 'Bấm đây là xong! Máy rảnh sẽ tự nhận và làm ngay.'],
      ['[data-jobs]', 'Video đang làm, chờ duyệt, đã đăng… đều hiện ở đây. Bấm <b>Xem &amp; duyệt</b> khi mình gọi nhé ♡'],
    ] },
    simpleVideo: { when: '#sp-n', steps: [
      ['#sp-n', 'Muốn làm mấy video? Gõ số rồi bấm <b>Tạo</b>: mình tự chọn chủ đề, viết, vẽ, dựng và đăng luôn.'],
      ['#sp-own', 'Muốn tự đặt chủ đề thì bấm đây, mỗi dòng một video.'],
      ['#sp-vids', 'Bấm để mở danh sách video đang làm và đã đăng của kênh.'],
      ['#sp-set', 'Bấm để chọn giọng đọc, dạng video, kiểu ảnh và ngày đăng.'],
    ] },
    channel: { when: '#c-save', steps: [
      ['#c-name', 'Đặt tên kênh thật kêu vào nhé.'],
      ['#c-language', 'Ngôn ngữ của video: giọng đọc và chữ đều theo cái này.'],
      ['#c-format', 'Video dài 16:9 hay Short dọc 9:16?'],
      ['#c-niche', '<b>Chủ đề chính</b> của kênh: bắt buộc phải có, để mình biết viết về cái gì.'],
      ['#sec-niche', 'Chưa biết làm kênh gì? Bấm <b>Tìm ý tưởng</b>: mình tìm trên mạng những ngách ít người làm mà dễ thắng.'],
      ['.studio-config-nav, .vf-set nav', 'Các phần thiết lập khác nằm trong <b>Nâng cao</b>. Mục nào cũng có sẵn mặc định, không cần sửa hết đâu.'],
      ['#c-save', 'Xong thì bấm đây. Thế là có kênh mới!'],
    ] },
  };
  let tourBusy = false;
  function tourHere(force = false) {
    const t = Object.entries(TOURS).find(([, x]) => document.querySelector(x.when));
    if (!t || tourBusy || document.querySelector('#vf-uipick')) return;   // not over the portal's "which face?" question
    const [id, def] = t, key = `vf-tour-${id}`;
    if (!force && def.manual) return;
    try { if (!force && localStorage.getItem(key)) return; localStorage.setItem(key, '1'); } catch {}
    document.body.classList.remove('menu');   // the tour is starting: the phone's open menu would cover what it points at
    const steps = def.steps.map(([sel, text]) => [document.querySelector(sel), text]).filter(([el]) => el && el.offsetParent !== null);
    if (steps.length) runTour(steps);
  }
  function runTour(steps) {
    tourBusy = true;
    // the app's own mascot guides now (one look since 2026-12-09, no anime characters)
    const m = { ...current(), name: 'Hướng dẫn', color: '#e0412f', cut: true }, pic = '/static/art/ui/note_info.webp';
    const box = document.createElement('div'); box.className = 'tg'; box.setAttribute('role', 'dialog'); box.setAttribute('aria-label', 'Hướng dẫn');
    box.innerHTML = `<div class="tg-hole"></div><div class="tg-guide" style="--muse:${m.color}"><figure class="tg-pic cut"><img src="${esc(pic)}" alt=""></figure>
      <div class="tg-bubble"><b>${esc(m.name)}</b><p></p><div class="tg-nav"><span class="tg-count"></span><button type="button" class="btn small" data-tg="skip">Bỏ qua</button><button type="button" class="btn small" data-tg="back">‹</button><button type="button" class="btn small primary" data-tg="next">Tiếp ▸</button></div></div>
      <span class="tg-hand" aria-hidden="true">👉</span></div>`;
    document.body.append(box);
    let i = 0;
    const hole = box.querySelector('.tg-hole'), guide = box.querySelector('.tg-guide'), hand = box.querySelector('.tg-hand');
    const place = () => {
      const [el, text] = steps[i];
      const r = el.getBoundingClientRect(), pad = 8;
      Object.assign(hole.style, { left: `${r.left - pad}px`, top: `${r.top - pad}px`, width: `${r.width + pad * 2}px`, height: `${r.height + pad * 2}px` });
      guide.querySelector('p').innerHTML = text;
      box.querySelector('.tg-count').textContent = `${i + 1}/${steps.length}`;
      box.querySelector('[data-tg="back"]').disabled = i === 0;
      box.querySelector('[data-tg="next"]').textContent = i === steps.length - 1 ? 'Xong ♡' : 'Tiếp ▸';
      const gw = Math.min(420, innerWidth - 24), below = r.bottom + 16 + 220 < innerHeight;
      const left = Math.max(12, Math.min(innerWidth - gw - 12, r.left + r.width / 2 - gw / 2));
      Object.assign(guide.style, { width: `${gw}px`, left: `${left}px`, top: below ? `${r.bottom + 18}px` : 'auto', bottom: below ? 'auto' : `${innerHeight - r.top + 18}px` });
      guide.classList.toggle('above', !below);
      Object.assign(hand.style, { left: `${Math.max(4, r.left - 44)}px`, top: `${r.top + Math.min(r.height / 2, 40) - 18}px` });
    };
    const show = () => { steps[i][0].scrollIntoView({ block: 'center', behavior: 'smooth' }); setTimeout(place, 380); };
    const end = () => { box.remove(); tourBusy = false; removeEventListener('resize', place); removeEventListener('keydown', key, true); removeEventListener('hashchange', end); };
    const key = (ev) => { if (ev.key === 'Escape') end(); else if (ev.key === 'ArrowRight') go(1); else if (ev.key === 'ArrowLeft') go(-1); };
    const go = (d) => { if (i + d >= steps.length) return end(); i = Math.max(0, i + d); show(); };
    box.addEventListener('click', (ev) => { const b = ev.target.closest('[data-tg]'); if (!b) return; if (b.dataset.tg === 'skip') end(); else go(b.dataset.tg === 'next' ? 1 : -1); });
    addEventListener('resize', place); addEventListener('keydown', key, true);
    addEventListener('hashchange', end);   // another page: the guide of this one goes with it
    show();
  }
  // a choice box whose chosen text does not fit gets two columns (and always says the whole text on hover)
  let fitCtx = null;
  function fitSelects() {
    fitCtx = fitCtx || document.createElement('canvas').getContext('2d');
    document.querySelectorAll('#view .grid > div > select, #view .grid > div > input:not([type]), #view .grid > div > input[type="text"], #view .grid > div > input[type="url"]').forEach((el) => {
      const cell = el.parentElement, text = el.matches('select') ? el.selectedOptions[0]?.textContent || '' : el.value || el.placeholder || '';
      el.title = text;
      if (!el.clientWidth || cell.classList.contains('wide')) return;
      cell.style.gridColumn = '';
      const cs = getComputedStyle(el); fitCtx.font = `${cs.fontWeight} ${cs.fontSize} ${cs.fontFamily}`;
      if (fitCtx.measureText(text).width + (el.matches('select') ? 64 : 34) > el.clientWidth) cell.style.gridColumn = 'span 2';
    });
    stylePicker();
  }
  // the picture style: ready-made styles to pick from, the character pointing at them
  const STYLES = [
    ['🎬 Điện ảnh chân thực', 'cinematic photo, realistic, natural light, shallow depth of field, subtle film grain'],
    ['🎨 Tranh kỹ thuật số', 'cinematic digital painting, dramatic lighting, rich colors, highly detailed'],
    ['🌸 Anime', 'anime illustration, clean line art, soft cel shading, detailed background'],
    ['✨ Anime điện ảnh', 'anime key visual, cinematic composition, volumetric light, vivid colors, detailed background, sharp line art'],
    ['🧸 Hoạt hình 3D', '3D animated film still, soft global illumination, expressive characters, vibrant colors'],
    ['💧 Màu nước ấm', 'warm watercolor illustration, soft light, gentle colors, paper texture'],
    ['💥 Truyện tranh', 'comic book illustration, bold ink lines, flat vivid colors, halftone shading'],
    ['🏮 Tranh Á Đông', 'traditional East Asian ink and color painting, soft brush strokes, muted earthy palette, rice paper texture'],
    ['🌆 Neon đêm', 'neon-lit night scene, cyberpunk color palette, wet reflections, cinematic lighting, high contrast'],
    ['📷 Hoài cổ', 'vintage 1990s film photo, warm faded colors, soft grain, nostalgic mood'],
  ];
  window.VFStylePicker = () => stylePicker();
  function stylePicker() {
    const ta = document.querySelector('#c-style_prompt');
    if (!ta || ta.dataset.picker) return;
    ta.dataset.picker = '1';
    const m = current(), box = document.createElement('div');
    box.className = 'sp'; box.style.setProperty('--muse', m.color);
    box.innerHTML = `<figure class="sp-guide"><img src="${esc(gifOf(m) || srcOf(m))}" alt=""><span aria-hidden="true">👉</span></figure>
      <div class="sp-body"><p><b>${esc(m.name)}:</b> Chọn một phong cách có sẵn, hoặc tự viết bên dưới nhé.</p>
      <div class="sp-chips">${STYLES.map(([n, v], i) => `<button type="button" data-sp="${i}" aria-pressed="${ta.value.trim() === v}">${n}</button>`).join('')}</div></div>`;
    ta.before(box);
    box.onclick = (ev) => {
      const b = ev.target.closest('[data-sp]'); if (!b) return;
      ta.value = STYLES[+b.dataset.sp][1];
      ta.dispatchEvent(new Event('input', { bubbles: true })); ta.dispatchEvent(new Event('change', { bubbles: true }));
      box.querySelectorAll('[data-sp]').forEach((x) => x.setAttribute('aria-pressed', String(x === b)));
    };
  }
  document.addEventListener('change', (ev) => { if (ev.target.matches?.('#view select')) setTimeout(fitSelects, 30); });
  document.addEventListener('click', (ev) => { if (ev.target.closest('.studio-config-list button, .studio-all')) setTimeout(fitSelects, 60); });
  addEventListener('resize', () => { clearTimeout(fitSelects.t); fitSelects.t = setTimeout(fitSelects, 200); });
  // ---------------------------------------------------------------- art on the work screens (page banner, card art, portraits)
  // Where the face is in each built-in picture, measured with Pillow: [face centre across %, face centre down %,
  // head height % of the picture, picture width / height]. Banners, card slices and round portraits crop on it.
  const PA_FOCAL = {
    camellya: [50, 62, 6, .98],
    '2b': [51, 10, 9, .52], acheron: [49, 23.5, 6, .89], aerith: [61, 10, 9, .65], aglaea: [62, 17, 6, 1.1], albedo: [50, 21, 7, .83], arlecchino: [46, 35.5, 6, 1.18],
    beidou: [54, 22, 9, 1.21], blackswan: [39.5, 29, 10, 1.24], candace: [49.5, 38, 8, .99], clorinde: [56.5, 32, 7, 1.17], dehya: [51, 25.5, 7, 1.27], eula: [50.5, 26, 6, 1.04],
    hancock: [55.5, 8.5, 9, .49], himeko: [52, 49, 6, .89], jade: [52.3, 29, 6, .81], jean: [46.7, 25.5, 7, 1.02], jingliu: [48, 22.5, 7, 1.05], kafka: [50.5, 31.5, 6, 1.03],
    lisa: [50, 18.7, 8, .93], makima: [49, 10, 9, .6], mavuika: [45.3, 40, 5, 1.07], mitsuri: [50, 13.5, 10, .7], nami: [50, 15, 16, .6], navia: [56, 28, 7, 1.09],
    ningguang: [58, 20.5, 9, 1.48], raiden: [51, 23.7, 8, 1], robin: [42, 14, 16, .56], rosaria: [45, 19, 7, 1.08], ruanmei: [51.5, 36.5, 6, .98], shenhe: [55, 26, 7, 1.15],
    tifa: [50, 7.5, 10, .43], xilonen: [50, 22.5, 9, 1.38], yae: [51.5, 19, 7, 1.07], yelan: [46, 26, 7, 1.01], yor: [68.5, 11.5, 10, .8],
    // NIKKE: read off a 10% grid picture by picture (they shared one guess before, so tall ears and hats took the frame)
    'nk-ade': [44, 11.5, 13.5, .43], 'nk-anis': [46, 15, 11.5, .47], 'nk-anissparklingsummer': [36, 32.5, 14, .65], 'nk-aria': [55.5, 11.5, 11.5, .44], 'nk-bay': [43, 15, 12, .51], 'nk-blanc': [52, 18.5, 10.5, .73],
    'nk-brid': [46.5, 14, 11.5, .88], 'nk-cinderella': [44.5, 11.5, 12.5, 1.08], 'nk-crow': [57, 9.5, 12, .51], 'nk-crown': [56.5, 14.5, 12, .89], 'nk-d': [61, 11.5, 12.5, .72], 'nk-delta': [57, 11.5, 14.5, .56],
    'nk-diesel': [40, 13, 11, .62], 'nk-dolla': [41.5, 16, 12, .44], 'nk-dorothy': [37, 11, 12.5, .56], 'nk-elegg': [56.5, 14, 13, .54], 'nk-emma': [59, 12, 10, .37], 'nk-eunhwa': [67, 19.5, 12, .41],
    'nk-flora': [46.5, 23.5, 13, .66], 'nk-folkwang': [55, 11, 12.5, .36], 'nk-frima': [47.5, 13, 13.5, .54], 'nk-grave': [45, 9, 11.5, .69], 'nk-guillotine': [38, 15, 17, .58], 'nk-guilty': [63.5, 15.5, 14, .58],
    'nk-harran': [57.5, 18.5, 10.5, .89], 'nk-helm': [50, 12.5, 10.5, .73], 'nk-isabel': [49.5, 13, 12.5, 1.23], 'nk-julia': [54.5, 12, 11.5, .74], 'nk-leona': [62.5, 16.5, 10.5, .59], 'nk-ludmilla': [38.5, 15, 11.5, .71],
    'nk-maiden': [54, 14, 11.5, .79], 'nk-mana': [56.5, 12, 14, .35], 'nk-marciana': [58.5, 11, 12.5, .51], 'nk-mary': [35.5, 13.5, 16, .48], 'nk-maxwell': [46.5, 11.5, 12, .92], 'nk-mihara': [47.5, 11.5, 13, .56],
    'nk-milk': [51, 14, 11.5, .34], 'nk-miranda': [39, 15, 14, .53], 'nk-modernia': [54.5, 12, 13.5, .87], 'nk-moran': [60, 9.5, 12, .51], 'nk-naga': [54, 12, 14.5, .37], 'nk-noir': [50.5, 18.5, 10.5, .61],
    'nk-papillon': [60.5, 15, 13.5, .97], 'nk-pepper': [57, 14, 15.5, .44], 'nk-phantom': [55, 18.5, 11, .56], 'nk-poli': [35, 14.5, 12.5, .70], 'nk-privaty': [56, 11, 11, .56], 'nk-quency': [45, 15, 12, .53],
    'nk-rapi': [56, 14, 11, .46], 'nk-rapiredhood': [48, 15, 14.5, .57], 'nk-rapunzel': [47.5, 18.5, 12.5, .85], 'nk-redhood': [59, 17, 11.5, .90], 'nk-rosanna': [48.5, 11, 12.5, .48], 'nk-rouge': [55, 11.5, 14, .71],
    'nk-rupee': [42, 15.5, 13.5, .53], 'nk-sakura': [55.5, 13.5, 12, .49], 'nk-scarlet': [44.5, 19.5, 11, .91], 'nk-soda': [47.5, 12, 14, .70], 'nk-sugar': [47, 13.5, 12.5, .89], 'nk-tia': [50, 13.5, 12, .48],
    'nk-tove': [55.5, 14, 13.5, .42], 'nk-trina': [54.5, 17.5, 11, .54], 'nk-viper': [50, 11.5, 13.5, .37], 'nk-volume': [48, 20.5, 14.5, .62], 'nk-yan': [54, 11.5, 12, .77], 'nk-yulha': [57, 11, 13.5, .47],
    'nk-yuni': [42.5, 13.5, 16, .56],
  };
  // the owner's own pictures have no measurement: assume a face a little above the middle. A very small face is not
  // blown up past the picture's own sharpness (head counted as at least 7% of the height).
  // A built-in picture not measured here yet falls back on the cover's table (FOCUS: face x, y, real size, how much of the
  // height the figure takes), guessing the head as about a ninth of the figure.
  const paFocal = (m) => {
    const c = !PA_FOCAL[m.id] && !m.own && typeof FOCUS !== 'undefined' ? FOCUS[m.id] : null;
    const f = PA_FOCAL[m.id] || (c ? [c[0], c[1], Math.max(6, Math.min(16, (c[4] || 85) / 9.5)), c[2] && c[3] ? c[2] / c[3] : .8] : [50, 24, 16, .7]);
    return { x: f[0] / 100, y: f[1] / 100, h: Math.max(f[2], 7) / 100, ar: f[3] };
  };
  const paVars = (m) => { const f = paFocal(m); return `--fx:${f.x};--fy:${f.y};--fh:${f.h}`; };
  // a picture cropped on the face: the frame's own CSS says where the face sits (--px, --py) and how big (--k)
  // The first time a picture is fetched lazily; once it has loaded, later redraws of the same card (the lists redraw
  // every few seconds) ask for it at once from memory, so the art does not blink.
  const paSeen = new Set();
  document.addEventListener('load', (ev) => { const t = ev.target; if (t?.tagName === 'IMG' && t.closest?.('.mg-host.pa, .pa-portrait, .pa-ban-art')) paSeen.add(t.getAttribute('src')); }, true);
  const paFace = (m, lazy = true) => { const src = srcOf(m), had = paSeen.has(src) || src === srcOf(current()); return `<img class="${m.cut ? 'cut' : 'framed'}" src="${esc(src)}" alt="" ${lazy && !had ? 'decoding="async" loading="lazy"' : had ? 'decoding="sync"' : 'decoding="async"'} style="${paVars(m)}">`; };
  // every channel and machine has its own cast member, always the same one (picked from its id among the built-in
  // cast, so it does not change when the owner adds pictures); a machine never takes the companion's place
  // Pictures whose figure is not a standing one (lying, flying, a wide scene: wider than about 0.9 of its height) are kept
  // for the banner: a card's narrow frame would show them tiny. Found when a card measures its figure (fitFigures in
  // hub.js), remembered on this browser, and the card then takes the next standing one.
  const WIDE = new Set((() => { try { return JSON.parse(localStorage.getItem('vf-wide') || '[]'); } catch { return []; } })());
  const markWide = (src) => { if (WIDE.has(src)) return false; WIDE.add(src); try { localStorage.setItem('vf-wide', JSON.stringify([...WIDE].slice(-300))); } catch {} return true; };
  function paHostOf(key, notCurrent = false, avoid = null) {
    const given = window.VF_HUB?.muse?.(key), fixed = given && all().find((x) => x.id === given);
    if (fixed && !WIDE.has(srcOf(fixed))) return fixed;  // the owner's own choice for this channel or machine (a standing figure)
    let h = 7; for (const ch of String(key)) h = (h * 31 + ch.charCodeAt(0)) >>> 0;
    // always the same face for the same key (a card is recognised by it); pictures without a clean cut-out (they carry
    // their own background and its edges) are kept for the cover, where they are framed
    const POOL = BUILT.filter((x) => x.cut);
    let m = POOL[h % POOL.length];
    if (notCurrent && m.id === current().id) m = POOL[(h + 1 + (h >>> 8) % (POOL.length - 1)) % POOL.length];
    // a wide one: the next standing one after it (the others keep theirs)
    for (let i = 0; i < POOL.length && (WIDE.has(srcOf(m)) || avoid?.has(srcOf(m)) || (notCurrent && m.id === current().id)); i++) m = POOL[(POOL.indexOf(m) + 1) % POOL.length];
    return m;
  }
  const paHost = (key, machine = false, avoid = null) => { const m = paHostOf(key, machine, avoid); return `<span class="mg-host pa" title="${esc(m.name)}" style="--muse:${m.color}" data-pa-key="${esc(key)}"${machine ? ' data-pa-m="1"' : ''}>${paFace(m)}</span>`; };
  // a small framed face for loading / empty states and speech: paPortrait() is the companion, paPortrait(m) anyone
  const paPortrait = (m = current(), cls = '') => `<span class="pa-portrait ${cls}" style="--muse:${m.color}" aria-hidden="true">${paFace(m)}</span>`;
  // the same crop for plain CSS (an empty .pa-portrait, the review card's side picture): numbers for the companion
  function paRoot() {
    const m = current(), f = paFocal(m), st = document.documentElement.style;
    const at = (n, wide, px, py) => { const w = n * wide, P = (c, s, a) => (Math.abs(1 - s) < .02 ? 50 : Math.max(-400, Math.min(500, ((c - a * s) / (1 - s)) * 100))); return `${P(px, w, f.x).toFixed(1)}% ${P(py, n, f.y).toFixed(1)}% / auto ${(n * 100).toFixed(0)}%`; };
    st.setProperty('--pa-face', at(.52 / f.h, f.ar, .5, .5));   // square frame: the head fills half of it
    st.setProperty('--pa-bust', `${(f.x * 100).toFixed(0)}% ${Math.max(-400, Math.min(500, ((.2 - f.y * (.17 / f.h)) / (1 - .17 / f.h)) * 100)).toFixed(1)}% / auto ${((.17 / f.h) * 100).toFixed(0)}%`);  // tall frame: face in the upper fifth
    const jp = String(m.jp || '').replace(/["\\]/g, '');   // her name in big outlined letters under short pages
    st.setProperty('--pa-jp', `"${jp}"`); st.setProperty('--pa-jp-n', String(Math.max(4, jp.length)));
    document.documentElement.classList.toggle('pa-cut', !funnyOn() && !!m.cut && !m.fx && !m.wide && !m.own);  // only a clean cut-out makes a good silhouette (not a splash full of effects)
  }
  // the strip at the top of every inner page of the portal: the page's name, a manga number, and the character
  const PA_PAGES = { queue: ['Hàng đợi', 'キュー', '02'], machines: ['Máy làm video', 'マシン', '03'], new: ['Kênh mới', '新チャンネル', '04'], import: ['Lấy kênh từ một máy', 'インポート', '04'], keys: ['Tài khoản & dịch vụ AI', 'キー', '05'], admins: ['Người quản trị', 'スタッフ', '06'] };
  const PA_TABS = { overview: 'Video', videos: 'Video', stats: 'Số liệu', comments: 'Bình luận', settings: 'Cài đặt', form: 'Mọi thiết lập', machines: 'Máy chạy kênh' };
  function paPage() {
    const p = location.hash.replace(/^#\/?/, '').split('?')[0].split('/').map((s) => { try { return decodeURIComponent(s); } catch { return s; } });
    if (p[0] !== 'hub' || !p[1]) return null;
    if (p[1] === 'c' && p[2]) {
      const link = [...document.querySelectorAll('#side a[href]')].find((a) => { try { return decodeURIComponent(a.getAttribute('href')).startsWith(`#/hub/c/${p[2]}/`) && a.querySelector('img'); } catch { return false; } });
      const pic = link?.querySelector('img')?.getAttribute('src') || '', name = (document.querySelectorAll('#crumbs a')[1]?.textContent || link?.textContent || 'Kênh').trim();
      return { chan: true, title: name, jp: 'チャンネル', no: '', sub: PA_TABS[p[3]] || PA_TABS.overview, pic, who: paHostOf(p[2]) };
    }
    if (p[1] === 'm' && p[2]) return { title: (document.getElementById('crumbs')?.lastChild?.textContent || '').trim() || 'Máy', jp: 'マシン', no: '03', sub: 'Máy làm video', who: paHostOf('m' + p[2], true) };
    const x = PA_PAGES[p[1]];
    return x ? { title: x[0], jp: x[1], no: x[2], sub: '' } : null;
  }
  let paBan = null, paKey = '', paWho = '';
  function pageBanner() {
    const view = document.getElementById('view'); if (!view) return;
    const info = R()?.uid?.() ? paPage() : null;
    const show = false && !!info && !view.querySelector('.kv') && [...view.children].some((x) => x !== paBan);   // the portal now looks like the local app: no manga strip over its pages
    document.documentElement.classList.toggle('pa-on', show);
    if (!show) { if (paBan?.parentNode) paBan.remove(); return; }
    if (!document.getElementById('pa-deco')) { const d = document.createElement('div'); d.id = 'pa-deco'; d.setAttribute('aria-hidden', 'true'); document.body.append(d); }  // fills the empty corner on wide screens
    const here = location.hash.split('?')[0], m = info.who || current(), key = [here, m.id, info.title, info.sub, info.pic].join('|');
    if (!paBan) { paBan = document.createElement('header'); paBan.id = 'pa-ban'; }
    if (key !== paKey) {
      const fresh = paKey.split('|')[0] !== here, had = !!paKey; paKey = key;
      const html = `<span class="pa-ban-art" aria-hidden="true">${paFace(m, false)}</span>${info.no ? `<span class="pa-ban-no" aria-hidden="true">${info.no}</span>` : ''}
        <span class="pa-ban-copy">${info.chan ? `<span class="pa-ban-ava">${info.pic ? `<img src="${esc(info.pic)}" alt="" onerror="this.remove()">` : ''}<i>${esc(info.title.slice(0, 1).toUpperCase())}</i></span>` : ''}
          <span class="pa-ban-txt"><small class="pa-ban-jp" aria-hidden="true">${esc(info.jp)}</small><strong role="heading" aria-level="1">${esc(info.title)}</strong>${info.sub ? `<small class="pa-ban-sub">${esc(info.sub)}</small>` : ''}</span></span>
        <span class="pa-ban-who" aria-hidden="true"><i>${esc(m.jp || '')}</i>${esc(m.name)}</span>`;
      const put = () => {
        if (paKey !== key) return;   // something newer came meanwhile
        paBan.className = `pa-ban ${info.chan ? 'pa-chan' : ''} ${fresh ? 'pa-in' : ''}`;
        paBan.style.setProperty('--muse', m.color);
        paBan.innerHTML = html;
        if (fresh) setTimeout(() => paBan.classList.remove('pa-in'), 600);
      };
      // the same page with another character: the new picture is decoded first, and only then swapped in (no blank, no jump)
      const src = srcOf(m);
      if (had && !fresh && !paSeen.has(src)) { const im = new Image(); im.src = src; (im.decode ? im.decode() : Promise.resolve()).catch(() => {}).finally(() => { paSeen.add(src); put(); }); }
      else put();
    }
    if (view.firstElementChild !== paBan) view.prepend(paBan);
  }
  // the companion changed (paint() sets --muse on the page): redo the banner and the CSS crop numbers
  function paWatch() {
    paWho = current().id + '|' + all().length; paRoot();
    new MutationObserver(() => { const id = current().id + '|' + all().length; if (id === paWho) return; paWho = id; paRoot(); pageBanner(); }).observe(document.documentElement, { attributes: true, attributeFilter: ['style'] });
    addEventListener('hashchange', () => setTimeout(pageBanner, 0));
  }
  window.VFPageArt = { focal: paFocal, vars: paVars, face: paFace, hostOf: paHostOf, host: paHost, portrait: paPortrait, markWide, isWide: (src) => WIDE.has(src) };

  // a page is drawn: start its guide (once), and offer to play it again
  let tourTimer = 0;
  function watchPages() {
    const view = document.getElementById('view'); if (!view) return;
    paWatch(); pageBanner();
    new MutationObserver((list) => {
      if (paBan && list.every((r) => [...r.addedNodes, ...r.removedNodes].every((n) => n === paBan))) return;  // only our own banner moved
      pageBanner();  // the page was redrawn: put the banner back before the screen paints (same element, no flicker)
      clearTimeout(tourTimer);
      tourTimer = setTimeout(() => {
        fitSelects();
        const has = Object.values(TOURS).some((x) => !x.manual && document.querySelector(x.when));
        let b = document.getElementById('tg-replay');
        if (has && !b) { b = document.createElement('button'); b.id = 'tg-replay'; b.type = 'button'; b.className = 'tg-replay'; b.innerHTML = '<span class="tg-chibi"><img src="/static/art/sticker/help.webp" alt="" draggable="false"></span><b class="tg-q" aria-hidden="true">?</b><span>Hướng dẫn</span>'; b.setAttribute('aria-label', 'Hướng dẫn'); b.onclick = () => tourHere(true); document.body.append(b); }
        if (!has && b) b.remove();
        if (has) tourHere(false);
      }, 700);
    }).observe(view, { childList: true });
  }

  // ---------------------------------------------------------------- the opening, and the cut-in when work starts
  // Opening (once per browser session): two slanted shutters carry the chosen character and the studio's name,
  // then slide apart onto the app. A click skips it.
  function opening() {
    try { if (sessionStorage.getItem('vf-opened')) return; sessionStorage.setItem('vf-opened', '1'); } catch { return; }
    if (matchMedia('(prefers-reduced-motion: reduce)').matches || document.getElementById('vf-splash') || (document.documentElement.dataset.focus === 'true' || document.documentElement.dataset.show === 'calm')) return;
    const m = current(), o = document.createElement('div');
    o.className = 'op'; o.style.setProperty('--muse', m.color);
    o.innerHTML = `<div class="op-a"></div><div class="op-b"></div><img class="op-char" src="${esc(srcOf(m))}" alt="">
      <div class="op-text"><small>おかえりなさい、監督</small><strong>KHẮM<br>STUDIO</strong><span>${esc(m.name)} đang mở studio…</span></div>`;
    document.body.append(o);
    const close = () => { o.classList.add('out'); setTimeout(() => o.remove(), 750); };
    o.onclick = close; setTimeout(close, 2100);
  }
  // Cut-in (like a skill cut-in in a game): a slanted band crosses the screen with her face and what she is doing
  const CUTS = [
    ['#n-go', 'リサーチ開始！', 'Đi săn ngách ngon đây…', '🔍'],
    ['#c-save', 'セーブ完了！', 'Ghi lại thiết lập kênh…', '💾'],
    ['[data-open]', 'チェックタイム！', 'Mở phòng duyệt video…', '🎬'],
    ['#md-ai', 'システム解析！', 'Đang soi cấu hình máy…', '🧠'],
  ];
  // So it never tires a daily user: each kind of action shows it once per browser session (o.once), it never plays in
  // focus mode or for someone who asked for less motion, and a click anywhere or Esc sends it away at once.
  // o.sub: a line under the text instead of her name; o.cls: an extra class; o.ms: how long it stays.
  function cutIn(jp, text, icon, o = {}) {
    if (matchMedia('(prefers-reduced-motion: reduce)').matches || (document.documentElement.dataset.focus === 'true' || document.documentElement.dataset.show === 'calm') || document.querySelector('.cutin, .fxl, .op')) return false;
    if (o.once) { try { if (sessionStorage.getItem('vf-cut:' + o.once)) return false; sessionStorage.setItem('vf-cut:' + o.once, '1'); } catch {} }
    const m = current(), c = document.createElement('div');
    c.className = 'cutin' + (o.cls ? ' ' + o.cls : ''); c.style.setProperty('--muse', m.color); c.setAttribute('aria-hidden', 'true');
    c.innerHTML = `<div class="cutin-band"><img src="${esc(gifOf(m) || srcOf(m))}" class="${gifOf(m) ? 'gif' : m.cut ? 'cut' : ''}" alt=""><div class="cutin-text"><small lang="ja">${jp}</small><strong>${icon} ${esc(text)}</strong><span>${esc(o.sub || m.name)}</span></div><i></i></div>`;
    document.body.append(c);
    const end = () => { c.remove(); removeEventListener('pointerdown', end, true); removeEventListener('keydown', key, true); };
    const key = (ev) => { if (ev.key === 'Escape') end(); };
    addEventListener('pointerdown', end, true); addEventListener('keydown', key, true);
    setTimeout(end, o.ms || 1900);
    return true;
  }
  document.addEventListener('click', (ev) => {
    const hit = CUTS.find(([sel]) => ev.target.closest(sel));
    if (hit && !ev.target.closest(hit[0]).disabled) cutIn(hit[1], hit[2], hit[3], { once: hit[0] });
  }, true);

  // ---------------------------------------------------------------- her voice: what she says about real things
  // Notices, empty lists and machine cards are spoken by the chosen character, always with the fact itself (the
  // title, the machine's name, the number). {t} a video's title, {c} a channel, {m} a machine, {n} a number.
  // Screen readers keep the plain sentence: callers show these lines aria-hidden next to it.
  const SAY = {
    review: ['Đạo diễn ơi~ tập “{t}” xong rồi nè, vào ngắm em… à nhầm, ngắm video đi ♡', '“{t}” đang hồi hộp chờ đạo diễn gật đầu đó~ đừng để em chờ lâu nha ♡', 'Bản dựng “{t}” lên bàn duyệt rồi! Đạo diễn mà khen là em đỏ mặt cho coi~', 'Đạo diễn ơi~ “{t}” ra rồi nè… ý em là ra bản dựng! Vào xem liền đi ♡'],
    scriptReview: ['Kịch bản “{t}” em thức cả đêm viết đó~ đạo diễn đọc rồi xoa đầu em nha ♡', 'Đ-đạo diễn ơi… kịch bản “{t}” chờ duyệt nè, đừng chê em nhiều quá nha~', 'Kịch bản “{t}” dài và… cứng cáp lắm đó đạo diễn~ đọc thử xem có vừa ý không ♡'],
    refs: ['“{t}” cần ảnh tham khảo~ đạo diễn chọn giúp em vài tấm thật xinh nha ♡', 'Em đang ngóng ảnh tham khảo cho “{t}” đó, đạo diễn đừng bắt em đợi mà~'],
    published: ['Lên sóng rồi! “{t}” đã đăng trên kênh {c}~ thưởng cho em đi đạo diễn ♡', '“{t}” vừa ra mắt khán giả kênh {c}! Tim em đập thình thịch luôn nè~', 'Thêm một tập nữa: “{t}” đã lên {c}! Đạo diễn giỏi quá, em mê mất rồi ♡', '“{t}” lên rồi! Lên… sóng kênh {c} đó nha, đạo diễn nghĩ đi đâu vậy ♡'],
    scheduled: ['“{t}” đã hẹn giờ lên sóng trên {c}~ tới giờ là em gọi đạo diễn dậy liền ♡', 'Xếp lịch phát “{t}” cho kênh {c} rồi nha! Hẹn hò là phải đúng giờ đó~'],
    done: ['“{t}” làm xong rồi nè đạo diễn~ khen em một câu đi ♡', 'Hoàn thành “{t}” rồi! Em mệt xỉu luôn… đạo diễn đỡ em với~', '“{t}” xong rồi~ đạo diễn làm em ra… sản phẩm nhanh ghê á ♡'],
    failed: ['Hức… “{t}” gặp lỗi rồi đạo diễn ơi, đừng giận em nha~ xem giúp em với!', 'Tập “{t}” phải dừng vì lỗi… em vụng quá à. Đạo diễn xem rồi cho em làm lại nha!', 'Em xin lỗi mà~ “{t}” chưa xong được, có lỗi cần đạo diễn ra tay cứu em!', 'Hức… “{t}” vào không được, kẹt cứng luôn rồi! Đạo diễn nhẹ tay sửa giúp em nha~'],
    machineOff: ['Máy {m} mất liên lạc rồi! Em gọi hoài không thấy trả lời… đạo diễn xem giúp mạng nha~', 'Em không gọi được máy {m} nữa! Bỏ em đi đâu mất tiêu rồi… tắt hay rớt mạng đó đạo diễn ơi!', 'Máy {m} vừa rời studio không nói một lời! Đạo diễn kiểm tra điện và mạng giúp em với~', 'Máy {m} rút ra… khỏi mạng mất rồi! Cắm lại cho em đi đạo diễn~'],
    machineBack: ['Máy {m} về lại studio rồi! Nhớ quá trời~ làm tiếp thôi đạo diễn ♡', 'Máy {m} kết nối lại rồi nè! Em giao việc tiếp liền nha~', 'Máy {m} cắm lại rồi nè, vừa khít luôn~ mình làm tiếp nha đạo diễn ♡'],
    machineHot: ['Nóng quá đạo diễn ơi~ GPU máy {m} lên {n}°C rồi, em muốn cởi bớt… tản nhiệt ra quá!', 'Máy {m}: GPU {n}°C! Người em nóng ran luôn… cho em nghỉ một chút nha~', 'GPU máy {m} đang {n}°C đó! Đạo diễn quạt cho em mát với~', 'Máy {m} nóng {n}°C rồi… đạo diễn làm mạnh quá đó, cho em thở chút đã~'],
    machinePaused: ['Máy {m} đang tạm dừng… em ngồi ngoan chờ đạo diễn xử lý nè~', 'Máy {m} phải dừng tay rồi! Đạo diễn xem lý do bên dưới giúp em nha~'],
    diskLow: ['Máy {m} chỉ còn {n} GB ổ đĩa! Chật quá em thở không nổi… dọn bớt giúp em nha~', 'Ổ đĩa máy {m} sắp đầy rồi, còn {n} GB thôi! Đạo diễn nới chỗ cho em với~', 'Ổ đĩa máy {m} còn {n} GB thôi! To quá nhét không vừa nữa rồi đạo diễn ơi~'],
    ramHigh: ['Máy {m} gần hết RAM ({n} GB)! Em chạy hụt hơi luôn rồi đạo diễn ơi~', 'RAM máy {m} sắp đầy: {n} GB! Đầu em quay mòng mòng rồi nè…', 'RAM máy {m} đầy tới {n} GB rồi! Đạo diễn cho vào nhiều quá, em ôm không xuể~'],
    queueEmpty: ['Lịch quay trống trơn à~ đạo diễn ơi, mình làm tập mới đi, em rảnh lắm đó ♡', 'Chưa có video nào trong hàng đợi… giao việc cho em đi, đừng để em buồn mà~', 'Studio đang rảnh: 0 video trong hàng đợi! Hay là… mình hẹn hò chút đi đạo diễn ♡', 'Hàng đợi trống trơn~ đạo diễn không… làm gì em sao? Ý em là làm video á ♡'],
    filterEmpty: ['Mục này chưa có video nào hết á~', 'Em lục tung lên rồi… 0 video ở mục này thôi đạo diễn ơi!'],
    noLinked: ['Kênh có sẵn rồi nè, chỉ chưa nối thôi~ bấm Liên kết ở dưới là xong nha ♡', 'Nối kênh vào là em đọc được lượt xem liền~ bấm Liên kết ở dưới nha'],
    noChannels: ['Studio chưa có kênh nào hết~ đạo diễn mở kênh đầu tiên cho em debut đi ♡', 'Chưa có kênh nào à… tạo một kênh đi, em nóng lòng lên sóng lắm rồi~'],
    noMachines: ['Chưa có máy nào trong tổ sản xuất hết! Đạo diễn thêm một máy cho em đỡ cô đơn nha~', 'Em chưa có máy nào để dựng video… ghép máy đầu tiên đi đạo diễn ♡'],
    noReview: ['Không còn video nào chờ duyệt~ đạo diễn nghỉ tay, uống trà với em nha ♡', 'Bàn duyệt trống trơn rồi! Giờ đạo diễn chỉ cần ngắm em thôi~', 'Hết video chờ duyệt rồi~ đạo diễn rảnh tay thì… xoa đầu em cũng được ♡'],
    noNotes: ['Chưa có thông báo nào hết~ có tin gì là em thì thầm với đạo diễn ngay ♡', 'Yên ắng quá à… 0 thông báo mới. Đạo diễn nhớ em không~'],
  };
  // one line under a machine's name, from the state the card already shows
  const MACHINE_SAY = {
    work: ['{stage} {n}%'],
    busy: ['đang nhận việc, còn {n} video chờ'],
    idle: ['đang rảnh, giao việc đi đạo diễn', 'sẵn sàng rồi, đạo diễn giao việc nhé'],
    setup: ['đang chuẩn bị đồ nghề'],
    paused: ['đang tạm dừng, chờ đạo diễn xem'],
    off: ['máy đang tắt — liên lạc cuối {ago}'],
    never: ['chưa tới studio lần nào'],
  };
  const STAGE_SAY = { research: 'đang tìm ý tưởng', script: 'đang viết kịch bản', voice: 'đang thu giọng', images: 'đang vẽ ảnh', sheets: 'đang duyệt ảnh mẫu', clips: 'đang quay clip', thumbnail: 'đang vẽ thumbnail', sound: 'đang làm tiếng động và nhạc', render: 'đang dựng phim', download: 'đang tải video nguồn', transcribe: 'đang nghe chép lời', translate: 'đang dịch phụ đề' };
  // the studio's own words for the plain page names; shown as a small second line, never instead of the name
  const LINGO = { dash: 'Phim trường', queue: 'Lịch quay của studio', machines: 'Tổ sản xuất', review: 'Chờ đạo diễn duyệt', channels: 'Các kênh của studio', keys: 'Tủ chìa khoá', admins: 'Ê-kíp' };
  const fill = (s, d = {}) => s.replace(/\{(\w+)\}/g, (_, k) => { const v = String(d[k] ?? ''); return k === 't' && v.length > 70 ? v.slice(0, 68) + '…' : v; });
  // the same thing always gets the same variant (seed: its id), so a list does not change its words on every redraw
  const variant = (list, seed) => { let h = 7; for (const ch of String(seed ?? Math.random())) h = (h * 31 + ch.charCodeAt(0)) >>> 0; return list[h % list.length]; };
  // She says it with feeling: a cry that fits the news in front, and an exclamation mark where a flat full stop was.
  const CRY = {
    bad: ['Ối!', 'Á!', 'Chết rồi!', 'Trời ơi!', 'Ôi không!'], good: ['Yay!', 'Tuyệt quá!', 'Xong rồi nè!', 'Hoan hô!'],
    ask: ['Đạo diễn ơi!', 'Này này!', 'Ting ting!'], quiet: ['Ơ kìa!', 'Hmm…', 'Im ắng ghê!'],
  };
  const MOOD = { failed: 'bad', machineOff: 'bad', machineHot: 'bad', machinePaused: 'bad', diskLow: 'bad', ramHigh: 'bad', published: 'good', scheduled: 'good', done: 'good', machineBack: 'good',
    review: 'ask', scriptReview: 'ask', refs: 'ask', queueEmpty: 'quiet', filterEmpty: 'quiet', noChannels: 'quiet', noLinked: 'quiet', noMachines: 'quiet', noReview: 'quiet', noNotes: 'quiet' };
  const exclaim = (kind, text, seed) => {
    let t = String(text || '').trim();
    t = t.replace(/\.$/, '!').replace(/([^!?…♡.~])$/, '$1!');          // a flat ending becomes a shout; "?", "…" and "♡" keep theirs
    t = t.replace(/\. (?=[A-ZÀ-ỸĐ“])/g, '! ');                        // and so do the sentences inside
    const cry = variant(CRY[MOOD[kind]] || [], String(seed ?? '') + kind);
    if (!cry || /^(Đạo diễn ơi|Đ-đạo diễn|Em xin lỗi|Hức|Lên sóng rồi|Nóng quá|Hết video)/.test(t)) return t;   // these already open with a cry of their own
    return `${cry} ${t}`;
  };
  const say = (kind, d, seed) => (SAY[kind] ? exclaim(kind, fill(variant(SAY[kind], seed), d), seed) : '');
  const isShout = (line) => CRY.bad.some((c) => String(line || '').startsWith(c)) || /^(Hức|Em xin lỗi|Nóng quá)/.test(String(line || ''));
  // A balloon as a manga draws it: her words, a sound word lettered at its corner (描き文字) and a small emotion mark
  // (漫符): a drop of sweat, a sparkle, a heart, three dots; a shout gets impact strokes, a wish gets blush lines.
  const moodOf = (line) => { const t = String(line || ''); return isShout(t) ? 'bad' : Object.keys(CRY).find((k) => CRY[k].some((c) => t.startsWith(c))) || (/♡\s*$/.test(t) ? 'ask' : /…/.test(t) ? 'quiet' : 'good'); };
  const SFX = { bad: ['ガーン', 'ドキッ', 'ヒィッ', 'あわわ'], good: ['キラッ', 'ヤッター', 'パァァ', 'えへへ'], ask: ['ドキドキ', 'チラッ', 'ソワソワ', 'もじもじ'], quiet: ['シーン…', 'ふぁ〜', 'ポツン', 'じー…'] };
  const svg = (cls, body) => `<svg class="${cls}" viewBox="0 0 24 24" aria-hidden="true" focusable="false">${body}</svg>`;
  const MARK = {
    bad: svg('fk-mark', '<path d="M12 2.5c4 6 6.5 9.2 6.5 12.4a6.5 6.5 0 0 1-13 0C5.500 11.7 8 8.500 12 2.500z" fill="#7dd3fc" stroke="#17111f" stroke-width="2" stroke-linejoin="round"/><path d="M9 15.500c0 1.800 1.200 3 2.800 3.200" fill="none" stroke="#fff" stroke-width="1.800" stroke-linecap="round"/>'),
    good: svg('fk-mark', '<path d="M11 1l2.300 7.700L21 11l-7.700 2.300L11 21l-2.300-7.700L1 11l7.700-2.300z" fill="#ffd36e" stroke="#17111f" stroke-width="1.700" stroke-linejoin="round"/><path d="M20 15l.900 2.600 2.600.900-2.600.900L20 22l-.900-2.600-2.600-.900 2.600-.900z" fill="#fff" stroke="#17111f" stroke-width="1.200" stroke-linejoin="round"/>'),
    ask: svg('fk-mark', '<path d="M12 21C5.500 15.500 2 11.800 2 8.200a5 5 0 0 1 10-1.400A5 5 0 0 1 22 8.200c0 3.600-3.500 7.300-10 12.800z" fill="#ff4fa3" stroke="#17111f" stroke-width="1.900" stroke-linejoin="round"/><path d="M6.500 7.500c.300-1.300 1.300-2 2.500-2" fill="none" stroke="#fff" stroke-width="1.700" stroke-linecap="round"/>'),
    quiet: svg('fk-mark', '<path d="M5 13h.010M12 13h.010M19 13h.010" fill="none" stroke="#17111f" stroke-width="4" stroke-linecap="round"/>'),
  };
  const STROKES = {
    bad: svg('fk-lines', '<path d="M3 21 9.500 12M10.500 22.500 13 13M17.500 22l1-8.500" fill="none" stroke="#17111f" stroke-width="2.600" stroke-linecap="round"/>'),
    ask: svg('fk-lines blush', '<path d="M3 17l4-9M9.500 17l4-9M16 17l4-9" fill="none" stroke="#ff4fa3" stroke-width="2.400" stroke-linecap="round"/>'),
  };
  const balloon = (line, mood) => { const m = SFX[mood] ? mood : moodOf(line); return `<span class="fuki${m === 'bad' ? ' shout' : ''}" data-mood="${m}" aria-hidden="true">${esc(line)}<i class="fk-sfx" lang="ja">${variant(SFX[m], String(line))}</i>${MARK[m]}${STROKES[m] || ''}</span>`; };
  const machineLine = (state, d = {}, seed) => (MACHINE_SAY[state] ? fill(variant(MACHINE_SAY[state], seed), { ...d, stage: STAGE_SAY[d.stage] || 'đang làm video' }) : '');
  // her face, small and round, beside what she says
  const face = (cls = '', who = '') => { const m = (who && paHostOf(who, String(who).startsWith('m') && !window.VF_HUB?.muse?.(who))) || current(); return m ? `<span class="gv-face ${cls}" aria-hidden="true" style="--muse:${esc(m.color)}"><img src="${esc(srcOf(m))}" alt="" decoding="async"></span>` : ''; };
  // a notice at the bottom of the screen, in her words; a screen reader hears the plain sentence
  function toastSay(line, plain, link, who = '') {
    const box = document.getElementById('toasts');
    if (!box || !line) return;
    const el = document.createElement(link ? 'a' : 'div');
    el.className = 'toast gv-toast'; if (link) el.href = link;
    el.innerHTML = `${face('', who)}${balloon(line)}<span class="sr-only">${esc(plain || line)}</span>`;
    while (box.children.length > 3) box.firstChild.remove();
    box.append(el); setTimeout(() => el.remove(), 6000);
  }
  // A video went live: one cut-in, once ever for that video on this browser (its id is remembered).
  const AIRED = 'vf-aired';
  const aired = () => { try { return JSON.parse(localStorage.getItem(AIRED) || '[]'); } catch { return []; } };
  function markAired(ids) {  // videos already live when the page opened: never celebrated later
    try { localStorage.setItem(AIRED, JSON.stringify([...new Set([...aired(), ...ids])].slice(-400))); return true; } catch { return false; }
  }
  function celebrate(id, title) {
    if (aired().includes(id) || !markAired([id]) || document.hidden) return;
    const go = (left) => { if (document.querySelector('.cutin, .fxl, .op')) { if (left) setTimeout(() => go(left - 1), 2200); return; } cutIn('放送開始！', 'Lên sóng rồi!', '📡', { sub: title, cls: 'gv-air', ms: 2600 }); };
    go(2);
  }
  window.VFVoice = { say, isShout, balloon, machineLine, face, toast: toastSay, celebrate, markAired, cutIn, lingo: LINGO };
  if (window.VFStudio) Object.assign(window.VFStudio, { lingo: LINGO, voice: window.VFVoice });

  // ---------------------------------------------------------------- a little life: page turns, sparkles
  function fx() {
    const still = () => matchMedia('(prefers-reduced-motion: reduce)').matches;
    // a page turns like a manga page: the new one wipes in on a slant
    let pageWas = location.hash.split('?')[0];
    // ...and what is on it arrives in order: tiles, headings, cards, rows (waifu.css, "#view.fx-enter"). The mark stays
    // only while the page comes in, so cards redrawn later by fresh data just appear - they are not dealt again.
    const arrive = () => {
      const v = document.getElementById('view');
      if (!v || still() || (document.documentElement.dataset.focus === 'true' || document.documentElement.dataset.show === 'calm')) return;
      v.classList.add('fx-enter'); clearTimeout(arrive.t); arrive.t = setTimeout(() => v.classList.remove('fx-enter'), 1600);
    };
    arrive();
    addEventListener('vf-splash-out', () => { paint(true); arrive(); });
    addEventListener('hashchange', () => {
      const pageNow = location.hash.split('?')[0], same = pageNow === pageWas; pageWas = pageNow;
      if (!same) arrive();
      if (still() || same || document.documentElement.classList.contains('vt-morph')) return;
      const v = document.getElementById('view'); if (!v) return;
      v.classList.remove('mg-turn'); void v.offsetWidth; v.classList.add('mg-turn');
    });
    // the menu is redrawn on every page: keep the thanks item
    const side = document.getElementById('side');
    // work pages (anything with a table or a form, but never the overview) are marked data-dense: no petals, no sparkles there
    const root = document.documentElement, view = document.getElementById('view');
    let denseTimer = 0;
    const markDense = () => {
      const home = /^#?\/?(hub|home)?\/?(\?.*)?$/.test(location.hash);
      root.toggleAttribute('data-dense', !home && !!view?.querySelector('table, form, input, select, textarea'));
    };
    const markSoon = () => { clearTimeout(denseTimer); denseTimer = setTimeout(markDense, 120); };
    if (view) new MutationObserver(markSoon).observe(view, { childList: true });
    addEventListener('hashchange', markSoon); markDense();
    // sparkles follow the mouse (not on touch screens, not on work pages, not in focus mode)
    let last = 0;
    document.addEventListener('pointermove', (ev) => {
      if (ev.pointerType !== 'mouse' || still() || ev.timeStamp - last < 45 || root.hasAttribute('data-dense') || (root.dataset.focus === 'true' || root.dataset.show === 'calm')) return;
      last = ev.timeStamp;
      const sp = document.createElement('i'); sp.className = 'mg-spark'; sp.textContent = ['✦', '♡', '✧', '★'][Math.floor(Math.random() * 4)];
      sp.style.cssText = `left:${ev.clientX}px;top:${ev.clientY}px;--dx:${(Math.random() - 0.5) * 40}px;--c:${['#ff4fa3', '#8b5cff', '#3ee6ff', '#ffd36e'][Math.floor(Math.random() * 4)]}`;
      document.body.append(sp); setTimeout(() => sp.remove(), 900);
    }, { passive: true });
  }

  // ---------------------------------------------------------------- every page: credits, sakura, the card
  // the credits live on their own page ("♡ Thanks to"), opened from the menu and from a small link at the bottom
  function credits() {
    let f = document.getElementById('wf-credits');
    f?.remove();   // no credits line at the bottom of the pages (a local app): the credits stay in the menu

  }
  function thanks() {
    const d = dialog();
    const card = (m) => `<a class="wf-thx" href="${esc(m.wiki || '#')}" target="_blank" rel="noopener noreferrer" style="--muse:${m.color}"><img src="${esc(srcOf(m))}" alt="" loading="lazy"><span><strong>${esc(m.name)}</strong><small>${esc(m.series || '')}</small></span></a>`;
    d.innerHTML = `<div class="wf-picker-head"><div><span class="mg-eyebrow">スペシャルサンクス · SPECIAL THANKS</span><h2>♡ Thanks to</h2></div><button type="button" class="btn icon-only" data-close aria-label="Đóng">×</button></div>
      <p class="wf-thx-lead">Studio này có các cô ấy bầu bạn. Cảm ơn tác giả, hoạ sĩ và nhà phát hành của từng bộ truyện, game; ảnh lấy từ các wiki Fandom và Azur Lane Wiki (bấm vào ảnh để mở trang nguồn). Bản quyền nhân vật và hình ảnh thuộc về họ: HoYoverse (Genshin Impact, Honkai: Star Rail, Zenless Zone Zero), Kuro Games (Wuthering Waves), SHIFT UP (NIKKE), Manjuu · Yongshi · Yostar (Azur Lane), Square Enix (Final Fantasy VII, NieR), cùng tác giả của các bộ manga và anime có mặt ở đây. Các clip ngắn ở màn hình mở web và trong studio là tác phẩm của người hâm mộ, thuộc về tác giả của chúng. Đây là trang cá nhân, phi thương mại.</p>
      <div class="wf-thx-grid">${BUILT.map(card).join('')}</div>
      <p class="wf-thx-lead">Icon ứng dụng: <a href="https://github.com/microsoft/fluentui-emoji" target="_blank" rel="noopener noreferrer">Fluent Emoji</a> (Microsoft, MIT).</p>
      <p class="wf-thx-lead">Mặt sau thẻ theme: <a href="https://opengameart.org/content/fantasy-card-dark-cosmic" target="_blank" rel="noopener noreferrer">Fantasy Card - Dark Cosmic</a> (OpenGameArt, CC0).</p>
      <p class="wf-thx-lead">Ảnh hài của theme おもしろ: khung hình từ các GIF anime trên <a href="https://tenor.com/search/anime-funny-reaction-gifs" target="_blank" rel="noopener noreferrer">Tenor</a>.</p>
      <h3 class="wf-thx-h">Ảnh động (GIF) · <a href="https://tenor.com" target="_blank" rel="noopener noreferrer">Tenor</a></h3>
      <div class="wf-thx-gifs">${Object.keys(GIFS).map((g) => `<a href="${GIFS[g]}" target="_blank" rel="noopener noreferrer"><img src="${G}${g}.webp" alt="" loading="lazy"><small>${esc(BUILT.find((m) => m.gif === g)?.name || g)}</small></a>`).join('')}</div>
      ${custom.length ? `<h3 class="wf-thx-h">Ảnh bạn thêm từ link</h3><div class="wf-thx-grid">${custom.map(card).join('')}</div>` : ''}
      <p class="wf-thx-lead">Phông chữ: Be Vietnam Pro, Baloo 2, Zen Maru Gothic (Google Fonts).</p>`;
    if (!d.open) d.showModal();
  }
  function petals() {
    if (document.querySelector('.wf-sakura') || matchMedia('(prefers-reduced-motion: reduce)').matches) return;
    const box = document.createElement('div'); box.className = 'wf-sakura'; box.setAttribute('aria-hidden', 'true');
    for (let i = 0; i < 8; i++) {  // a few, behind the page (the stylesheet hides them on work pages)
      const p = document.createElement('i');
      p.style.cssText = `left:${Math.random() * 100}%;animation-delay:${-Math.random() * 18}s;animation-duration:${12 + Math.random() * 12}s;--s:${0.5 + Math.random() * 0.8};--x:${-60 + Math.random() * 120}px`;
      box.append(p);
    }
    document.body.append(box);
  }
  // black or white, whichever reads on a colour (relative luminance): tags and the tape are written in it
  const inkOn = (hex) => { const h = String(hex || '').replace('#', ''), f = h.length === 3 ? h.replace(/./g, '$&$&') : h.slice(0, 6); if (!/^[0-9a-f]{6}$/i.test(f)) return '#fff'; const [r, g, b] = [0, 2, 4].map((i) => { const v = parseInt(f.slice(i, i + 2), 16) / 255; return v <= .03928 ? v / 12.92 : Math.pow((v + .055) / 1.055, 2.4); }); return .2126 * r + .7152 * g + .0722 * b > .3 ? '#0b0716' : '#fff'; };
  window.VFInk = inkOn;
  function paint(force) {
    const m = current();
    document.documentElement.style.setProperty('--muse', m.color); document.documentElement.style.setProperty('--muse-ink', inkOn(m.color));
    document.documentElement.style.setProperty('--muse-img', `url("${srcOf(m)}")`);
    // the cover is drawn anew only when it would look different (or when asked): a redraw plays its whole entrance again
    document.querySelectorAll('.kv').forEach((h) => { const t = document.createElement('div'); t.innerHTML = hero(!!h.dataset.hub); const k = t.firstElementChild; if (!force && k.className === h.className.replace(/\s*\bnews\b/, '') && k.querySelector('.kv-fig img')?.getAttribute('src') === h.querySelector('.kv-fig img')?.getAttribute('src')) return; h.replaceWith(k); });
    window.VF_HUB?.cover?.();
    document.querySelectorAll('.worker-character.wf-worker').forEach((i) => { i.src = srcOf(m); i.classList.toggle('cut', !!m.cut); i.classList.toggle('framed', !m.cut); });
  }
  function placeCard() {
    const side = document.getElementById('side');
    if (!side) return;
    let slot = side.querySelector('.wf-card-slot');
    if (!slot) { slot = document.createElement('div'); slot.className = 'wf-card-slot'; side.append(slot); }
    slot.innerHTML = sideCard();
  }
  document.addEventListener('click', (ev) => {
    if (ev.target.closest('.wf-prev')) return step(-1);
    if (ev.target.closest('.wf-next')) return step(1);
    if (ev.target.closest('[data-tour-replay]')) return tourHere(true);
    if (ev.target.closest('[data-thanks]')) return thanks();
    if (ev.target.closest('.wf-pick')) return picker();
  });
  function watchSide() {
    const side = document.getElementById('side');
    if (!side) return;
    new MutationObserver(() => { if (!side.querySelector('.wf-card-slot')) placeCard(); }).observe(side, { childList: true });
    placeCard();
  }
  if (window.VFStudio) Object.assign(window.VFStudio, { hero, brand });
  const choose = (title, cur) => new Promise((done) => { picker({ done, cur, title }); const h = document.querySelector('#wf-picker h2'); if (h && title) h.textContent = title; });
  window.VFWaifu = { current, pick, picker, choose, srcOf, all };
  document.addEventListener('DOMContentLoaded', () => {
    document.documentElement.style.setProperty('--muse-img', `url("${srcOf(current())}")`);
    try { backdrop(); } catch {}
    const scrolled = () => { const on = (window.scrollY || document.documentElement.scrollTop) > 12; if (on) document.documentElement.dataset.scrolled = '1'; else delete document.documentElement.dataset.scrolled; };
    window.addEventListener('scroll', scrolled, { passive: true }); scrolled();
    opening(); credits(); petals(); watchPages(); fx(); document.documentElement.style.setProperty('--muse', current().color); document.documentElement.style.setProperty('--muse-ink', inkOn(current().color));
    let tries = 0; const wait = setInterval(() => { if (R()?.uid?.() || ++tries > 40) { clearInterval(wait); loadCustom(); } }, 1500);  // the portal signs in a moment later
  });
})();

// ==================================================================== SHOW TIME
// The pointer's hit where it clicks, a lock on the main buttons, a short scene when a video is started, numbers that
// count up. Decoration only: none of it takes a click or holds anything back, and all of it is off in focus mode and for
// someone who asked for less motion. The sight and the bullet holes are drawn here, from shapes; the star of a scene is one of the studio's clips.
(() => {
  const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));   // (each block of this file has its own)
  'use strict';
  const root = document.documentElement;
  const off = () => matchMedia('(prefers-reduced-motion: reduce)').matches || (root.dataset.focus === 'true' || root.dataset.show === 'calm');
  const el = (cls, html = '', css = '') => { const d = document.createElement('div'); d.className = cls; d.setAttribute('aria-hidden', 'true'); d.innerHTML = html; if (css) d.style.cssText = css; return d; };
  const rnd = (a, b) => a + Math.random() * (b - a);

  // ---- a hit where the mouse clicks
  document.addEventListener('pointerdown', (ev) => {
    if (ev.pointerType !== 'mouse' || ev.button !== 0 || off()) return;
    const quiet = root.hasAttribute('data-dense'), n = quiet ? 0 : 7, turn = rnd(0, 360);
    const h = el('fx-hit', Array.from({ length: n }, (_, i) => `<i style="--a:${(turn + i * 360 / n).toFixed(0)}deg;--c:${['#3ee6ff', '#ff4fa3', '#ffd36e'][i % 3]}"></i>`).join(''), `translate:${ev.clientX}px ${ev.clientY}px`);
    document.body.append(h); setTimeout(() => h.remove(), 460);
  }, { capture: true, passive: true });

  // ---- a lock closes on the main button under the pointer
  let lock = null, locked = null;
  const unlock = () => { locked = null; lock?.classList.remove('on'); };
  document.addEventListener('pointerover', (ev) => {
    if (ev.pointerType !== 'mouse' || off()) return;
    const b = ev.target.closest?.('.btn.primary:not(:disabled), .kv-cta');
    if (!b) return unlock();
    if (b === locked) return;
    locked = b;
    if (!lock) { lock = el('fx-lock', '<i></i><i></i><i></i><i></i>'); document.body.append(lock); }
    const r = b.getBoundingClientRect(), p = 6;
    lock.style.cssText = `translate:${r.left - p}px ${r.top - p}px;width:${r.width + p * 2}px;height:${r.height + p * 2}px`;
    lock.classList.add('on');
  }, { passive: true });
  addEventListener('scroll', unlock, { passive: true }); addEventListener('hashchange', unlock); document.addEventListener('pointerdown', unlock, true);

  // ---- the scene when a video is started
  const SIGHT = `<svg class="fxl-aim" viewBox="0 0 150 150" fill="none" stroke="#fff" stroke-width="4" stroke-linecap="round"><circle cx="75" cy="75" r="52"/><circle cx="75" cy="75" r="30" stroke-width="2" stroke-dasharray="6 9"/><path d="M75 4v38M75 108v38M4 75h38M108 75h38"/><circle cx="75" cy="75" r="5" fill="#ff2d4a" stroke="none"/></svg>`;
  const hole = () => {  // a hole in glass: a dark middle and cracks of uneven length
    let d = ''; const n = 11;
    for (let i = 0; i < n; i++) { const a = (i / n) * Math.PI * 2 + rnd(-.2, .2), r = rnd(26, 54), m = rnd(.45, .7), k = a + rnd(-.22, .22); d += `M55 55L${(55 + Math.cos(k) * r * m).toFixed(1)} ${(55 + Math.sin(k) * r * m).toFixed(1)}L${(55 + Math.cos(a) * r).toFixed(1)} ${(55 + Math.sin(a) * r).toFixed(1)}`; }
    return `<path d="${d}" stroke="#fff" stroke-width="1.6" fill="none" stroke-linejoin="round" opacity=".9"/><circle cx="55" cy="55" r="15" fill="#ffffff2e" stroke="#fff" stroke-width="1"/><circle cx="55" cy="55" r="8" fill="#07040d" stroke="#ffe9a8" stroke-width="1.5"/>`;
  };
  // the star of each scene is one of the studio's own clips (static/art/clip): the ones that fit it
  // From the clips the owner ticked; each list starts with the one fetched ahead. POS: which part of the frame the band
  // keeps (percent from the top); FLIP: she stands on the left, where the words go, so the picture is mirrored.
  const CLIPS = { gun: [25, 26], race: [22], cut: [19, 20, 38] };
  const POS = { 25: 0, 26: 0, 22: 14, 19: 14, 20: 6, 38: 80 }, FLIP = new Set([26, 22]);
  const MUZZLE = { 25: [24, 24], 26: [4, 14] };  // where her gun's muzzle is in the band (percent): the flashes and the shells start there
  let shown = 0;
  const girl = (kind) => {
    const own = window.VFOwnMedia?.('cutin');
    if (own) { const it = own[Math.floor(Math.random() * own.length)]; shown = 0; return `<div class="fxl-girl">${it.kind === 'clip' ? `<video src="${esc(it.src)}" ${it.poster ? `poster="${esc(it.poster)}"` : ''} muted loop playsinline disablepictureinpicture preload="auto" style="object-position:50% 20%"></video>` : `<img src="${esc(it.src)}" alt="">`}</div><i class="fxl-shade"></i><i class="fxl-edge"></i>`; }
    const l = CLIPS[kind], n = l[Math.floor(Math.random() * l.length)]; shown = n; if (root.dataset.show === 'funny') return `<div class="fxl-girl"><img src="${window.VFFunny.of('clip' + n)}" alt=""></div><i class="fxl-shade"></i><i class="fxl-edge"></i>`; return `<div class="fxl-girl" style="--dir:${FLIP.has(n) ? -1 : 1}"><video src="/static/art/clip/c${n}.mp4" poster="/static/art/clip/c${n}.jpg" muted loop playsinline disablepictureinpicture preload="auto" style="object-position:50% ${POS[n] ?? 14}%${FLIP.has(n) ? ';scale:-1 1' : ''}"></video></div><i class="fxl-shade"></i><i class="fxl-edge"></i>`; };
  const SCENES = {
    gun: (sub) => {
      const shots = [.55, .65, .75].map((d, i) => { const hx = rnd(-260, 260), hy = (i % 2 ? 1 : -1) * rnd(90, 210); return `<i class="fxl-flash" style="--d:${d}s"></i><svg class="fxl-hole" viewBox="0 0 110 110" style="--d:${d + .03}s;--hx:calc(var(--x) + ${hx.toFixed(0)}px);--hy:calc(var(--y) + ${hy.toFixed(0)}px);--r:${rnd(0, 360).toFixed(0)}deg">${hole()}</svg><i class="fxl-shell" style="--d:${d}s;--sx:${(i % 2 ? -1 : 1) * rnd(70, 150)}px"></i>`; }).join('');
      return `<i class="fxl-dim"></i><div class="fxl-in">${girl('gun')}${shots}${SIGHT}<b class="fxl-word" lang="ja"><small lang="en">Action!</small>ドン！</b><span class="fxl-sub">${sub}</span></div>`;
    },
    race: (sub) => `<i class="fxl-dim"></i>${girl('race')}<i class="fxl-streak"></i><div class="fxl-lamps"><i style="--d:.2s"></i><i style="--d:.42s"></i><i style="--d:.64s"></i></div><b class="fxl-word" lang="ja"><small lang="en">Go!!</small>ブォン</b><span class="fxl-sub">${sub}</span>`,
    cut: (sub) => `<i class="fxl-dim"></i>${girl('cut')}<i class="fxl-blade" style="--d:.55s;--r:-13.5deg"></i><i class="fxl-blade" style="--d:.67s;--r:9deg;--cr:0;--cl:100%"></i><i class="fxl-flash"></i><b class="fxl-word" lang="ja"><small lang="en">Cut!!</small>ズバッ</b><span class="fxl-sub">${sub}</span>`,
  };
  let lastScene = '';
  function launch(x, y, sub = 'Roll camera', kind) {
    if (off() || document.querySelector('.fxl, .cutin, .op')) return false;
    const kinds = Object.keys(SCENES).filter((k) => k !== lastScene);
    lastScene = SCENES[kind] ? kind : kinds[Math.floor(Math.random() * kinds.length)];
    const sc = el(`fxl fxl-${lastScene}`, SCENES[lastScene](String(sub).replace(/[&<>"']/g, '')), `--x:${Math.round(x ?? innerWidth / 2)}px;--y:${Math.round(y ?? innerHeight / 2)}px;--muse:${getComputedStyle(root).getPropertyValue('--muse').trim() || '#ff4fa3'}`);
    const mz = MUZZLE[shown];
    if (mz) { const bh = Math.min(innerHeight * .7, innerWidth * .58); sc.style.setProperty('--mx', `${Math.round((-.02 + 1.04 * mz[0] / 100) * innerWidth)}px`); sc.style.setProperty('--my', `${Math.round(innerHeight / 2 - bh / 2 + bh * mz[1] / 100)}px`); }
    sc.style.setProperty('--muse-ink', (window.VFInk || (() => '#fff'))(getComputedStyle(root).getPropertyValue('--muse').trim()));
    document.body.append(sc); setTimeout(() => sc.remove(), 2250);
    const v = sc.querySelector('video'); if (v) { v.muted = true; v.play().catch(() => {}); }  // until it plays, its still picture is there
    return true;
  }
  // the clips are fetched ahead, a little after the page has settled, so the scene starts moving at once
  const warm = () => { if (off() || navigator.connection?.saveData) return; for (const n of new Set(Object.values(CLIPS).map((l) => l[0]))) { const l = document.createElement('link'); l.rel = 'prefetch'; l.as = 'video'; l.href = `/static/art/clip/c${n}.mp4`; document.head.append(l); } };
  if (document.readyState === 'complete') setTimeout(warm, 6000); else addEventListener('load', () => setTimeout(warm, 6000));
  // The scene is played by the page that made the video, once it really is in the queue (hub.js: VFShow.launch); the
  // local app has no such moment of its own, so there the button that starts a video plays it.
  document.addEventListener('click', (ev) => {
    const b = ev.target.closest?.('#nv-go');
    if (!b || b.disabled || b.getAttribute('aria-busy') === 'true' || window.VF_HUB) return;
    const r = b.getBoundingClientRect(); launch(r.left + r.width / 2, r.top + r.height / 2, 'Vào hàng đợi!');
  }, true);

  // ---- the numbers of a page count up once when it opens
  let counted = '';
  const countUp = () => {
    try { if (sessionStorage.getItem('vf-cu:' + location.hash)) return; } catch {}
    if (off() || counted === location.hash) return;
    const ns = [...document.querySelectorAll('#view .mg-kpi b')].filter((b) => /^\d[\d.,]*$/.test(b.textContent.trim()) && !b.children.length);
    if (!ns.length) return;
    counted = location.hash; try { sessionStorage.setItem('vf-cu:' + location.hash, '1'); } catch {}
    for (const b of ns) {
      const text = b.textContent.trim(), to = +text.replace(/[.,]/g, ''), t0 = performance.now(), ms = 700 + Math.min(500, to * 4);
      if (!(to > 0)) continue;
      b.style.fontVariantNumeric = 'tabular-nums';
      const tick = (t) => { if (!b.isConnected) return; const k = Math.min(1, (t - t0) / ms), v = Math.round(to * (1 - Math.pow(1 - k, 3))); b.textContent = k < 1 ? v.toLocaleString('vi') : text; if (k < 1) requestAnimationFrame(tick); };
      b.textContent = '0'; requestAnimationFrame(tick);
    }
  };
  addEventListener('hashchange', () => { counted = ''; });
  const view = document.getElementById('view');
  if (view) new MutationObserver(() => setTimeout(countUp, 60)).observe(view, { childList: true });

  // ---- two small secrets: the tab calls the director back while it is left, and ↑↑↓↓←→←→ B A plays a scene
  let titleWas = '';
  const AWAY = '♡ Quay lại đi, đạo diễn…';
  document.addEventListener('visibilitychange', () => {
    if (document.hidden) { if (!off()) { titleWas = document.title; document.title = AWAY; } }
    else if (document.title === AWAY && titleWas) document.title = titleWas;
  });
  const CODE = ['ArrowUp', 'ArrowUp', 'ArrowDown', 'ArrowDown', 'ArrowLeft', 'ArrowRight', 'ArrowLeft', 'ArrowRight', 'b', 'a'];
  let at = 0;
  document.addEventListener('keydown', (ev) => {
    if (ev.target.closest?.('input, textarea, select, [contenteditable]')) { at = 0; return; }
    at = ev.key === CODE[at] || ev.key.toLowerCase() === CODE[at] ? at + 1 : ev.key === CODE[0] ? 1 : 0;
    if (at === CODE.length) { at = 0; launch(innerWidth / 2, innerHeight / 2, 'Bí mật của studio ♡'); }
  });

  window.VFShow = { launch };
})();

// ==================================================================== THE CHOSEN CLIPS, AROUND THE PORTAL
// The clips the owner ticked as the good ones (static/art/clip), each where its pose fits: standing ones beside a
// question and the Ctrl+K list, sitting and lying ones at the foot of every page and next to the channel cards.
// The number after a clip is where she is in the frame (percent from the left for a tall cut, from the top for a wide one).
(() => {
  const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));   // (each block of this file has its own)
  'use strict';
  const root = document.documentElement;
  const still = () => matchMedia('(prefers-reduced-motion: reduce)').matches || !!navigator.connection?.saveData;
  const TALL = { 4: 48, 9: 45, 14: 50, 19: 72, 16: 47, 22: 30, 25: 56, 38: 48, 36: 44, 24: 43, 32: 53, 3: 46, 27: 26 };
  const WIDE = { 2: 5, 11: 30, 37: 15, 27: 15, 20: 30, 22: 20, 41: 20, 3: 0, 32: 0, 7: 20, 19: 14 };
  // what the strip at the foot of a page says: a different line for each page, changing every day
  const LOUNGE_TAGS = [['休憩中', 'Nghỉ chút đã, đạo diễn ♡'], ['撮影中', 'Máy quay đang chạy~'], ['準備OK', 'Sẵn sàng cho cảnh tiếp theo!'], ['お疲れ様', 'Vất vả rồi, đạo diễn ơi'],
    ['ファイト', 'Cố lên! Còn vài video nữa thôi'], ['ひとやすみ', 'Uống ngụm trà rồi làm tiếp nha'], ['本日の主役', 'Hôm nay ai lên sóng đây?'], ['カット！', 'Cắt! Cảnh này đẹp lắm'],
    ['NG集', 'Hậu trường vui hơn cả phim'], ['待機中', 'Em đứng chờ lệnh đạo diễn~'], ['次回予告', 'Tập sau còn hay hơn nữa'], ['ラストスパート', 'Về đích thôi, cả xưởng ơi!']];
  const hash = (s) => { let h = 7; for (const c of String(s)) h = (h * 31 + c.charCodeAt(0)) >>> 0; return h; };
  const pick = (set, seed) => { const k = Object.keys(set); return +k[(seed === undefined ? Math.floor(Math.random() * k.length) : hash(seed) % k.length)]; };
  const clip = (n, tall) => root.dataset.show === 'funny' ? `<span class="fx-clip" aria-hidden="true"><img src="${window.VFFunny.of('clip' + n)}" alt="" decoding="async"></span>` : `<span class="fx-clip" aria-hidden="true"><video poster="/static/art/clip/c${n}.jpg" data-src="/static/art/clip/c${n}.mp4" muted loop playsinline disablepictureinpicture preload="none" style="object-position:${tall ? `${TALL[n]}% 50%` : `50% ${WIDE[n]}%`}"></video></span>`;
  // a clip moves only while it is on screen (and never for someone who asked for less motion or to save data)
  const io = 'IntersectionObserver' in window ? new IntersectionObserver((es) => es.forEach((e) => {
    const v = e.target;
    if (e.isIntersecting && !still() && (root.dataset.focus !== 'true' && root.dataset.show !== 'calm')) { if (!v.src) v.src = v.dataset.src; v.muted = true; v.play().catch(() => {}); } else v.pause();
  }), { rootMargin: '80px' }) : null;
  const watch = (box) => box.querySelectorAll('video[data-src]').forEach((v) => io?.observe(v));

  // ---- lying or sitting at the foot of every page: one clip per page, the same one each time that page is opened
  const lounge = () => {
    // the owner took the TV off the foot of the pages: none is drawn, one left from before goes
    document.getElementById('fx-lounge')?.remove(); return;
    const page = document.getElementById('page'), view = document.getElementById('view');
    if (!page || !view || !view.children.length) return;
    const seat = location.hash.split('?')[0] || '#';
    let box = document.getElementById('fx-lounge');
    // the big clip belongs to the pages that are a stage (the overview, a channel's overview); a page of tables or forms
    // has none, and the rest get a small one
    const stageHere = /^#?\/?(hub|home)?\/?$/.test(seat) || /^#\/hub\/c\/[^/]+\/overview$/.test(seat);
    if (!stageHere && view.querySelector('table, form, input:not([type="search"]), select, textarea')) { box?.remove(); return; }
    if (box?.dataset.seat === seat) { box.classList.toggle('sm', !stageHere); return; }
    if (!box) { box = document.createElement('div'); box.id = 'fx-lounge'; }
    box.dataset.seat = seat; box.classList.toggle('sm', !stageHere);
    const own = window.VFOwnMedia?.('lounge'), day = new Date().toDateString(), tag = LOUNGE_TAGS[hash(seat + day) % LOUNGE_TAGS.length];
    const moving = own ? own.filter((x) => x.kind === 'clip' || /\.gif(\?|$)/i.test(x.src || '') || x.kind === 'gif') : [], it = moving.length ? moving[hash(seat + day) % moving.length] : null;
    const n = pick(WIDE, seat);
    const strip = it ? (it.kind === 'clip' ? `<span class="fx-clip" aria-hidden="true"><video poster="${esc(it.poster || '')}" data-src="${esc(it.src)}" muted loop playsinline disablepictureinpicture preload="none"></video></span>` : `<span class="fx-clip" aria-hidden="true"><img src="${esc(it.src)}" alt="" decoding="async"></span>`)
      : root.dataset.show === 'funny' ? clip(n, false) : `<span class="fx-clip" aria-hidden="true"><video poster="/static/art/clip/c${n}.jpg" data-src="/static/art/clip/c${n}.mp4" muted loop playsinline disablepictureinpicture preload="none" style="object-position:50% ${WIDE[n]}%"></video></span>`;
    box.innerHTML = `${strip}<span class="fx-tag" aria-hidden="true"><b lang="ja">${tag[0]}</b>${tag[1]}</span>`;
    io && box.querySelectorAll('video').length && document.querySelectorAll('.fx-clip video').forEach((v) => { if (!v.isConnected) io.unobserve(v); });
    const foot = document.getElementById('wf-credits');
    if (foot) foot.before(box); else page.append(box);
    watch(box);
  };
  // ---- the free place after the channel cards on the overview: she waits there for the next channel
  let tileEl = null;
  const tile = () => {
    const grid = document.querySelector('#view .mg-chans');
    if (!grid || grid.querySelector('.fx-tile') || !location.hash.startsWith('#/hub')) return;
    // the overview redraws its cards whenever a video changes state: the same tile goes back in, its clip carrying on
    const day = new Date().getDate();
    if (!tileEl || tileEl.dataset.day !== String(day)) {
      tileEl = document.createElement('a'); tileEl.className = 'fx-tile'; tileEl.href = '#/hub/new'; tileEl.dataset.day = day; tileEl.setAttribute('aria-label', 'Tạo kênh mới');
      tileEl.innerHTML = `${clip(pick(WIDE, 'tile' + day), false)}<span class="fx-tag" aria-hidden="true">✚ Kênh mới</span>`;
    }
    grid.append(tileEl); watch(tileEl);
    const v = tileEl.querySelector('video'); if (v?.src && !still() && (root.dataset.focus !== 'true' && root.dataset.show !== 'calm')) v.play().catch(() => {});
  };
  let soon = 0;
  const stage = () => { clearTimeout(soon); soon = setTimeout(() => { lounge(); tile(); }, 150); };
  const view = document.getElementById('view');
  addEventListener('vf-show', () => { document.querySelectorAll('.fx-clip video').forEach((v) => { if (root.dataset.show !== 'full') v.pause(); else if (v.src) v.play().catch(() => {}); }); stage(); });
  if (view) new MutationObserver(stage).observe(view, { childList: true, subtree: true });
  addEventListener('hashchange', stage);

  // ---- standing beside a question and beside the Ctrl+K list (wide screens)
  new MutationObserver((ms) => {
    for (const m of ms) for (const d of m.addedNodes) {
      if (d.nodeType !== 1 || !d.matches?.('dialog.vf-dlg, dialog.vf-cmd') || innerWidth <= 1000 || (root.dataset.focus === 'true' || root.dataset.show === 'calm')) continue;
      if (d.querySelector('[data-yes].danger, .btn.danger')) continue;  // nothing moves beside a question about deleting
      const s = document.createElement('span'); s.innerHTML = clip(pick(TALL), true);
      const c = s.firstElementChild; c.classList.add('fx-side'); d.append(c); watch(c);
    }
  }).observe(document.body, { childList: true });
})();
