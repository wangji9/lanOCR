from __future__ import annotations

import logging
import re
import time
import urllib.parse
from typing import Any

import httpx

from app.core.database import db

logger = logging.getLogger("lanocr.geo")

# Curated WGS-84 gazetteer covering Chinese cities/provinces, historical place names,
# and major international academic/literary hubs for instant offline-capable grounding.
# Tuple format: (lat, lng, modern_name, country, admin_level, aliases)
_RAW_GAZETTEER: list[tuple[float, float, str, str, str, list[str]]] = [
    # --- China Municipalities & Provincial Capitals ---
    (39.9042, 116.4074, "北京市", "中国", "直辖市", ["北京", "燕京", "京师", "顺天", "大都", "北平", "燕地", "燕赵", "beijing", "peking"]),
    (31.2304, 121.4737, "上海市", "中国", "直辖市", ["上海", "沪", "松江府", "shanghai"]),
    (39.0842, 117.2010, "天津市", "中国", "直辖市", ["天津", "津门", "tianjin"]),
    (29.5630, 106.5516, "重庆市", "中国", "直辖市", ["重庆", "巴县", "渝", "chongqing"]),
    (36.6512, 117.1201, "山东省济南市", "中国", "省会", ["济南", "历城", "历下", "齐州", "jinan"]),
    (36.8135, 118.0550, "山东省淄博市", "中国", "地级市", ["淄博", "zibo"]),
    (36.6431, 117.9665, "山东省淄博市淄川区", "中国", "古地名/区县", ["淄川", "般阳", "蒲家庄", "zichuan"]),
    (36.8460, 117.7710, "山东省滨州市邹平市长山镇", "中国", "古地名/镇", ["长山", "长山县", "长山镇"]),
    (36.4945, 117.8492, "山东省淄博市博山区", "中国", "区县", ["博山", "颜神镇"]),
    (36.7150, 117.5270, "山东省济南市章丘区", "中国", "古地名/区县", ["章丘", "绣惠"]),
    (37.1774, 119.9410, "山东省烟台市莱州市", "中国", "古地名/县级市", ["莱州", "掖县"]),
    (36.4567, 115.9854, "山东省聊城市", "中国", "古地名/地级市", ["聊城", "东昌", "东昌府"]),
    (35.1047, 118.3564, "山东省临沂市", "中国", "古地名/地级市", ["临沂", "沂州", "琅琊"]),
    (37.5131, 122.1204, "山东省威海市", "中国", "地级市", ["威海", "威海卫"]),
    (36.9765, 120.7107, "山东省烟台市莱阳市", "中国", "县级市", ["莱阳", "昌阳"]),
    (36.0671, 120.3826, "山东省青岛市", "中国", "计划单列市", ["青岛", "胶澳", "qingdao"]),
    (36.1912, 120.6143, "山东省青岛市崂山区", "中国", "山川名胜", ["崂山", "劳山", "laoshan"]),
    (36.6853, 118.4744, "山东省青州市", "中国", "古地名/县级市", ["青州", "益都", "广固", "qingzhou"]),
    (37.4638, 121.4479, "山东省烟台市", "中国", "地级市", ["烟台", "芝罘", "yantai"]),
    (37.8109, 120.7588, "山东省烟台市蓬莱区", "中国", "古地名/区县", ["蓬莱", "登州", "penglai"]),
    (36.2003, 117.0876, "山东省泰安市", "中国", "地级市", ["泰安", "taian"]),
    (36.2564, 117.1008, "山东省泰安市泰山", "中国", "山川名胜", ["泰山", "岱宗", "东岳", "taishan"]),
    (35.5809, 116.9862, "山东省曲阜市", "中国", "县级市", ["曲阜", "鲁国", "qufu"]),
    (36.2712, 120.0335, "山东省胶州市", "中国", "古地名/县级市", ["胶州", "jiaozhou"]),
    (36.7067, 119.1619, "山东省潍坊市", "中国", "地级市", ["潍坊", "潍县", "weifang"]),
    (35.4149, 116.5871, "山东省济宁市", "中国", "地级市", ["济宁", "任城", "jining"]),
    (36.6800, 118.6000, "山东省（齐鲁）", "中国", "省份", ["山东", "齐鲁", "山左", "shandong"]),
    (34.3416, 108.9398, "陕西省西安市", "中国", "省会", ["西安", "长安", "京兆", "镐京", "咸宁", "xian", "xi'an", "changan"]),
    (34.3296, 108.7090, "陕西省咸阳市", "中国", "地级市", ["咸阳", "xianyang"]),
    (34.3649, 107.2379, "陕西省宝鸡市", "中国", "地级市", ["宝鸡", "陈仓", "凤翔", "baoji"]),
    (35.2000, 108.9000, "陕西省", "中国", "省份", ["陕西", "关中", "秦地", "shaanxi"]),
    (37.8706, 112.5489, "山西省太原市", "中国", "省会", ["太原", "晋阳", "并州", "taiyuan"]),
    (40.0768, 113.3001, "山西省大同市", "中国", "地级市", ["大同", "平城", "云中", "datong"]),
    (34.8655, 110.4472, "山西省永济市（古蒲州）", "中国", "古地名/县级市", ["蒲州", "蒲坂", "永济", "河中府", "puzhou", "yongji"]),
    (36.0880, 111.5190, "山西省临汾市", "中国", "地级市", ["临汾", "平阳", "linfen"]),
    (37.5700, 112.2900, "山西省", "中国", "省份", ["山西", "晋", "山右", "shanxi"]),
    (32.0603, 118.7969, "江苏省南京市", "中国", "省会", ["南京", "金陵", "建康", "建业", "江宁", "应天府", "nanjing", "nanking"]),
    (31.2989, 120.5853, "江苏省苏州市", "中国", "地级市", ["苏州", "姑苏", "吴郡", "平江", "suzhou"]),
    (32.3942, 119.4129, "江苏省扬州市", "中国", "地级市", ["扬州", "广陵", "维扬", "江都", "yangzhou"]),
    (31.4912, 120.3119, "江苏省无锡市", "中国", "地级市", ["无锡", "锡山", "wuxi"]),
    (34.2058, 117.2841, "江苏省徐州市", "中国", "地级市", ["徐州", "彭城", "xuzhou"]),
    (32.2044, 119.4528, "江苏省镇江市", "中国", "地级市", ["镇江", "京口", "润州"]),
    (32.7812, 119.4589, "江苏省高邮市", "中国", "县级市", ["高邮", "秦邮"]),
    (34.5967, 119.2216, "江苏省连云港市", "中国", "古地名/地级市", ["连云港", "海州"]),
    (31.8112, 119.9741, "江苏省常州市", "中国", "地级市", ["常州", "毗陵", "延陵"]),
    (30.7522, 120.7509, "浙江省嘉兴市", "中国", "地级市", ["嘉兴", "秀州", "禾城"]),
    (32.9700, 119.4500, "江苏省", "中国", "省份", ["江苏", "江南", "江左", "jiangsu"]),
    (30.2741, 120.1551, "浙江省杭州市", "中国", "省会", ["杭州", "临安", "钱塘", "余杭", "武林", "hangzhou"]),
    (29.8683, 121.5440, "浙江省宁波市", "中国", "计划单列市", ["宁波", "明州", "庆元", "ningbo"]),
    (30.0303, 120.5802, "浙江省绍兴市", "中国", "地级市", ["绍兴", "会稽", "越州", "山阴", "shaoxing"]),
    (27.9938, 120.6994, "浙江省温州市", "中国", "地级市", ["温州", "永嘉", "wenzhou"]),
    (29.1800, 120.0900, "浙江省", "中国", "省份", ["浙江", "两浙", "越中", "zhejiang"]),
    (31.8206, 117.2272, "安徽省合肥市", "中国", "省会", ["合肥", "庐州", "hefei"]),
    (30.1300, 118.1700, "安徽省黄山市", "中国", "地级市", ["黄山", "徽州", "歙县", "huangshan"]),
    (30.6700, 117.2300, "安徽省", "中国", "省份", ["安徽", "皖", "anhui"]),
    (34.7466, 113.6253, "河南省郑州市", "中国", "省会", ["郑州", "郑县", "zhengzhou"]),
    (34.6197, 112.4540, "河南省洛阳市", "中国", "地级市", ["洛阳", "神都", "东都", "河南府", "luoyang"]),
    (34.7972, 114.3076, "河南省开封市", "中国", "地级市", ["开封", "汴京", "汴梁", "陈留", "大梁", "kaifeng"]),
    (33.8800, 113.6100, "河南省", "中国", "省份", ["河南", "中原", "中州", "豫", "henan"]),
    (30.5928, 114.3055, "湖北省武汉市", "中国", "省会", ["武汉", "武昌", "汉口", "汉阳", "江夏", "wuhan"]),
    (30.3350, 112.2397, "湖北省荆州市", "中国", "地级市", ["荆州", "江陵", "jingzhou"]),
    (32.0089, 112.1224, "湖北省襄阳市", "中国", "地级市", ["襄阳", "襄樊", "xiangyang"]),
    (30.9700, 112.2700, "湖北省", "中国", "省份", ["湖北", "荆楚", "楚地", "hubei"]),
    (28.2282, 112.9388, "湖南省长沙市", "中国", "省会", ["长沙", "潭州", "星沙", "changsha"]),
    (29.3571, 113.1289, "湖南省岳阳市", "中国", "地级市", ["岳阳", "巴陵", "岳州", "yueyang"]),
    (27.6100, 111.7100, "湖南省", "中国", "省份", ["湖南", "三湘", "湘", "hunan"]),
    (28.6820, 115.8579, "江西省南昌市", "中国", "省会", ["南昌", "洪都", "豫章", "nanchang"]),
    (29.7051, 116.0019, "江西省九江市", "中国", "地级市", ["九江", "浔阳", "江州", "庐山", "jiujiang"]),
    (27.6100, 115.7200, "江西省", "中国", "省份", ["江西", "赣", "jiangxi"]),
    (26.0745, 119.2965, "福建省福州市", "中国", "省会", ["福州", "三山", "闽州", "fuzhou"]),
    (24.4798, 118.0894, "福建省厦门市", "中国", "计划单列市", ["厦门", "鹭岛", "xiamen", "amoy"]),
    (24.8741, 118.6757, "福建省泉州市", "中国", "地级市", ["泉州", "刺桐", "温陵", "quanzhou"]),
    (26.0800, 117.9800, "福建省", "中国", "省份", ["福建", "八闽", "闽", "fujian"]),
    (23.1291, 113.2644, "广东省广州市", "中国", "省会", ["广州", "羊城", "番禺", "南海郡", "岭南", "guangzhou", "canton"]),
    (22.5431, 114.0579, "广东省深圳市", "中国", "计划单列市", ["深圳", "宝安", "鹏城", "shenzhen"]),
    (23.6570, 116.6226, "广东省潮州市", "中国", "地级市", ["潮州", "潮阳", "chaozhou"]),
    (23.3700, 113.4200, "广东省", "中国", "省份", ["广东", "粤", "guangdong"]),
    (22.8170, 108.3665, "广西壮族自治区南宁市", "中国", "首府", ["南宁", "邕州", "nanning"]),
    (25.2736, 110.2990, "广西壮族自治区桂林市", "中国", "地级市", ["桂林", "静江", "guilin"]),
    (23.8300, 108.7800, "广西壮族自治区", "中国", "自治区", ["广西", "guangxi"]),
    (20.0440, 110.1999, "海南省海口市", "中国", "省会", ["海口", "琼州", "琼崖", "haikou"]),
    (30.5728, 104.0668, "四川省成都市", "中国", "省会", ["成都", "锦官城", "蜀都", "益州", "chengdu"]),
    (29.5917, 103.4844, "四川省乐山市（峨眉山）", "中国", "地级市", ["峨眉山", "乐山", "嘉州", "leshan"]),
    (30.6500, 102.7100, "四川省", "中国", "省份", ["四川", "巴蜀", "天府", "川", "sichuan"]),
    (26.6470, 106.6302, "贵州省贵阳市", "中国", "省会", ["贵阳", "筑城", "guiyang"]),
    (25.0406, 102.7123, "云南省昆明市", "中国", "省会", ["昆明", "滇池", "kunming"]),
    (25.6065, 100.2676, "云南省大理白族自治州", "中国", "地级市", ["大理", "南诏", "dali"]),
    (24.9700, 101.4800, "云南省", "中国", "省份", ["云南", "滇", "彩云之南", "yunnan"]),
    (29.6500, 91.1000, "西藏自治区拉萨市", "中国", "首府", ["拉萨", "逻些", "吐蕃", "lhasa"]),
    (36.0611, 103.8343, "甘肃省兰州市", "中国", "省会", ["兰州", "金城", "lanzhou"]),
    (40.1421, 94.6619, "甘肃省敦煌市", "中国", "县级市", ["敦煌", "沙州", "莫高窟", "dunhuang"]),
    (36.6171, 101.7782, "青海省西宁市", "中国", "省会", ["西宁", "湟中", "xining"]),
    (38.4872, 106.2309, "宁夏回族自治区银川市", "中国", "首府", ["银川", "兴庆府", "西夏", "yinchuan"]),
    (43.8256, 87.6168, "新疆维吾尔自治区乌鲁木齐市", "中国", "首府", ["乌鲁木齐", "迪化", "urumqi"]),
    (42.9513, 89.1895, "新疆吐鲁番市", "中国", "地级市", ["吐鲁番", "高昌", "交河", "turpan"]),
    (41.7200, 82.9600, "新疆（西域）", "中国", "自治区", ["新疆", "西域", "xinjiang"]),
    (38.0428, 114.5149, "河北省石家庄市", "中国", "省会", ["石家庄", "shijiazhuang"]),
    (38.8738, 115.4648, "河北省保定市", "中国", "地级市", ["保定", "直隶", "baoding"]),
    (36.6256, 114.5390, "河北省邯郸市", "中国", "地级市", ["邯郸", "handan"]),
    (40.8424, 111.7492, "内蒙古自治区呼和浩特市", "中国", "首府", ["呼和浩特", "归绥", "hohhot"]),
    (41.8057, 123.4315, "辽宁省沈阳市", "中国", "省会", ["沈阳", "奉天", "盛京", "shenyang"]),
    (38.9140, 121.6147, "辽宁省大连市", "中国", "计划单列市", ["大连", "旅顺", "dalian"]),
    (43.8171, 125.3235, "吉林省长春市", "中国", "省会", ["长春", "changchun"]),
    (45.8038, 126.5350, "黑龙江省哈尔滨市", "中国", "省会", ["哈尔滨", "harbin"]),
    (22.3193, 114.1694, "中国香港特别行政区", "中国", "特别行政区", ["香港", "hong kong", "hongkong"]),
    (22.1987, 113.5439, "中国澳门特别行政区", "中国", "特别行政区", ["澳门", "macau", "macao"]),
    (25.0330, 121.5654, "中国台湾省台北市", "中国", "省会", ["台北", "台湾", "taipei", "taiwan"]),
    (35.8617, 104.1954, "中国", "中国", "国家", ["中国", "中华", "china", "zhongguo", "китай"]),
    # --- Russia & Eastern Europe ---
    (55.7558, 37.6173, "俄罗斯莫斯科", "俄罗斯", "首都", ["莫斯科", "moscow", "moskva", "москва", "moskau"]),
    (59.9311, 30.3609, "俄罗斯圣彼得堡", "俄罗斯", "直辖市", ["圣彼得堡", "彼得堡", "列宁格勒", "彼得格勒", "saint petersburg", "st. petersburg", "st petersburg", "санкт-петербург", "петербург", "ленинград", "spb"]),
    (56.8389, 60.6057, "俄罗斯叶卡捷琳堡", "俄罗斯", "城市", ["叶卡捷琳堡", "yekaterinburg", "екатеринбург"]),
    (43.1155, 131.8855, "俄罗斯符拉迪沃斯托克（海参崴）", "俄罗斯", "城市", ["海参崴", "符拉迪沃斯托克", "vladivostok", "владивосток"]),
    (55.0084, 82.9357, "俄罗斯新西伯利亚", "俄罗斯", "城市", ["新西伯利亚", "西伯利亚", "novosibirsk", "siberia", "сибирь"]),
    (61.5240, 105.3188, "俄罗斯", "俄罗斯", "国家", ["俄罗斯", "俄国", "沙俄", "苏联", "russia", "russian", "россия", "russland"]),
    # --- Germany & Continental Europe ---
    (52.5200, 13.4050, "德国柏林", "德国", "首都", ["柏林", "berlin"]),
    (51.3397, 12.3731, "德国莱比锡", "德国", "城市", ["莱比锡", "leipzig"]),
    (48.1351, 11.5820, "德国慕尼黑", "德国", "城市", ["慕尼黑", "munich", "münchen", "muenchen"]),
    (50.1109, 8.6821, "德国法兰克福", "德国", "城市", ["法兰克福", "frankfurt"]),
    (51.5413, 9.9158, "德国哥廷根", "德国", "大学城", ["哥廷根", "göttingen", "gottingen"]),
    (49.3988, 8.6724, "德国海德堡", "德国", "大学城", ["海德堡", "heidelberg"]),
    (50.9271, 11.5892, "德国耶拿", "德国", "大学城", ["耶拿", "jena"]),
    (48.5216, 9.0576, "德国图宾根", "德国", "大学城", ["图宾根", "tübingen", "tubingen"]),
    (50.7374, 7.0982, "德国波恩", "德国", "城市", ["波恩", "bonn"]),
    (53.5511, 9.9937, "德国汉堡", "德国", "城市", ["汉堡", "hamburg"]),
    (51.1657, 10.4515, "德国", "德国", "国家", ["德国", "德意志", "germany", "deutschland", "германия"]),
    (48.8566, 2.3522, "法国巴黎", "法国", "首都", ["巴黎", "paris", "париж"]),
    (45.7640, 4.8357, "法国里昂", "法国", "城市", ["里昂", "lyon"]),
    (46.2276, 2.2137, "法国", "法国", "国家", ["法国", "法兰西", "france", "frankreich"]),
    (51.5072, -0.1276, "英国伦敦", "英国", "首都", ["伦敦", "london", "лондон"]),
    (51.7520, -1.2577, "英国牛津", "英国", "大学城", ["牛津", "oxford"]),
    (52.2053, 0.1218, "英国剑桥", "英国", "大学城", ["剑桥", "cambridge"]),
    (55.9533, -3.1883, "英国爱丁堡", "英国", "城市", ["爱丁堡", "edinburgh"]),
    (50.0755, 14.4378, "捷克布拉格", "捷克", "首都", ["布拉格", "prague", "praha"]),
    (52.2297, 21.0122, "波兰华沙", "波兰", "首都", ["华沙", "warsaw", "warszawa"]),
    (55.3781, -3.4360, "英国", "英国", "国家", ["英国", "英格兰", "不列颠", "england", "britain", "uk", "united kingdom"]),
    (52.1601, 4.4970, "荷兰莱顿", "荷兰", "大学城", ["莱顿", "leiden", "leyde"]),
    (52.3676, 4.9041, "荷兰阿姆斯特丹", "荷兰", "首都", ["阿姆斯特丹", "amsterdam"]),
    (52.1326, 5.2913, "荷兰", "荷兰", "国家", ["荷兰", "netherlands", "holland"]),
    (41.9028, 12.4964, "意大利罗马", "意大利", "首都", ["罗马", "rome", "roma"]),
    (48.2082, 16.3738, "奥地利维也纳", "奥地利", "首都", ["维也纳", "vienna", "wien"]),
    # --- Asia-Pacific ---
    (21.0285, 105.8542, "越南河内", "越南", "首都", ["河内", "升龙", "hanoi", "hà nội"]),
    (10.8231, 106.6297, "越南胡志明市", "越南", "城市", ["胡志明市", "西贡", "ho chi minh", "saigon"]),
    (16.4637, 107.5909, "越南顺化", "越南", "古城", ["顺化", "hue", "huế"]),
    (14.0583, 108.2772, "越南", "越南", "国家", ["越南", "安南", "交趾", "vietnam", "việt nam"]),
    (35.6762, 139.6503, "日本东京", "日本", "首都", ["东京", "江户", "tokyo"]),
    (35.0116, 135.7681, "日本京都", "日本", "城市", ["京都", "平安京", "kyoto"]),
    (34.6937, 135.5023, "日本大阪", "日本", "城市", ["大阪", "osaka"]),
    (32.7503, 129.8779, "日本长崎", "日本", "城市", ["长崎", "nagasaki"]),
    (36.2048, 138.2529, "日本", "日本", "国家", ["日本", "扶桑", "东瀛", "japan"]),
    (37.5665, 126.9780, "韩国首尔", "韩国", "首都", ["首尔", "汉城", "seoul"]),
    (35.9078, 127.7669, "韩国（朝鲜半岛）", "韩国", "国家", ["韩国", "朝鲜", "高丽", "korea"]),
    (11.5564, 104.9282, "柬埔寨金边", "柬埔寨", "首都", ["金边", "phnom penh", "cambodia", "柬埔寨"]),
    (13.4125, 103.8670, "柬埔寨吴哥窟", "柬埔寨", "名胜", ["吴哥", "吴哥窟", "angkor"]),
    (1.3521, 103.8198, "新加坡", "新加坡", "国家/城市", ["新加坡", "星洲", "singapore"]),
    (13.7563, 100.5018, "泰国曼谷", "泰国", "首都", ["曼谷", "bangkok", "thailand", "泰国"]),
    (28.6139, 77.2090, "印度德里", "印度", "首都", ["新德里", "德里", "delhi", "new delhi"]),
    (20.5937, 78.9629, "印度", "印度", "国家", ["印度", "天竺", "身毒", "india"]),
    # --- Americas ---
    (40.7128, -74.0060, "美国纽约", "美国", "城市", ["纽约", "new york", "nyc"]),
    (42.3601, -71.0589, "美国波士顿", "美国", "城市", ["波士顿", "boston", "mit", "harvard"]),
    (37.7749, -122.4194, "美国旧金山", "美国", "城市", ["旧金山", "三藩市", "san francisco"]),
    (37.4275, -122.1697, "美国斯坦福（帕罗奥图）", "美国", "大学/科研地", ["斯坦福", "stanford", "palo alto", "silicon valley", "硅谷"]),
    (34.0522, -118.2437, "美国洛杉矶", "美国", "城市", ["洛杉矶", "los angeles"]),
    (38.9072, -77.0369, "美国华盛顿特区", "美国", "首都", ["华盛顿", "washington"]),
    (41.8781, -87.6298, "美国芝加哥", "美国", "城市", ["芝加哥", "chicago"]),
    (37.0902, -95.7129, "美国", "美国", "国家", ["美国", "美利坚", "usa", "united states", "america"]),
    (43.6532, -79.3832, "加拿大太华/多伦多", "加拿大", "城市", ["多伦多", "toronto", "canada", "加拿大"]),
    (-33.8688, 151.2093, "澳大利亚悉尼", "澳大利亚", "城市", ["悉尼", "sydney", "australia", "澳大利亚"]),
]

_ALIAS_INDEX: dict[str, dict[str, Any]] = {}
_SCAN_CANDIDATES: list[tuple[str, dict[str, Any]]] = []

for _lat, _lng, _modern, _country, _admin, _aliases in _RAW_GAZETTEER:
    _entry = {
        "lat": _lat,
        "lng": _lng,
        "modern_name": _modern,
        "country": _country,
        "admin_level": _admin,
        "canonical": _aliases[0],
    }
    for _al in _aliases:
        _k = _al.strip().lower()
        if _k:
            _ALIAS_INDEX[_k] = _entry
            _SCAN_CANDIDATES.append((_al.strip(), _entry))

# Match longer names first ("黑龙江省哈尔滨市" / "圣彼得堡" before "北京" / "德国")
_SCAN_CANDIDATES.sort(key=lambda item: len(item[0]), reverse=True)


def _is_valid_coord(lat: Any, lng: Any) -> bool:
    try:
        la = float(lat)
        ln = float(lng)
    except (TypeError, ValueError):
        return False
    if abs(la) > 85.05 or abs(ln) > 180.0:
        return False
    if abs(la) < 1e-4 and abs(ln) < 1e-4:
        return False
    return True


def _normalize_query(raw: str) -> str:
    txt = (raw or "").strip()
    txt = re.sub(r"[《》【】\[\]()（）\"'“”‘’,，。；;]", " ", txt)
    return re.sub(r"\s+", " ", txt).strip()


class GeoService:
    """Authoritative place-name scanner & multi-tier geocoder (gazetteer -> SQLite cache -> Nominatim/Photon)."""

    def __init__(self) -> None:
        self._last_nominatim_ts = 0.0

    def lookup_gazetteer(self, *candidates: str) -> dict[str, Any] | None:
        for cand in candidates:
            norm = _normalize_query(cand).lower()
            if not norm:
                continue
            if norm in _ALIAS_INDEX:
                return dict(_ALIAS_INDEX[norm])
            # Strip common Chinese suffixes like 市/省/县/区/州/府 when matching
            stripped = re.sub(r"(?:省|市|区|县|州|府|镇|乡|特别行政区|自治区)$", "", norm)
            if stripped and len(stripped) >= 2 and stripped in _ALIAS_INDEX:
                return dict(_ALIAS_INDEX[stripped])
        return None

    def scan_text_mentions(self, text: str, max_hits: int = 12) -> list[dict[str, Any]]:
        """Scan text deterministically for curated gazetteer place mentions."""
        raw = text or ""
        if not raw.strip():
            return []
        low = raw.lower()
        hits: list[dict[str, Any]] = []
        seen_modern: set[str] = set()
        for alias, entry in _SCAN_CANDIDATES:
            if entry["modern_name"] in seen_modern:
                continue
            al_low = alias.lower()
            matched = False
            if re.search(r"[\u4e00-\u9fff]", al_low):
                if len(al_low) >= 2 and al_low in low:
                    matched = True
            elif len(al_low) >= 4:
                if re.search(r"(?<![a-z0-9])" + re.escape(al_low) + r"(?![a-z0-9])", low):
                    matched = True
            if matched:
                seen_modern.add(entry["modern_name"])
                hits.append({"matched_name": alias, **entry})
                if len(hits) >= max_hits:
                    break
        return hits

    def _query_online_geocoder(self, query: str) -> dict[str, Any] | None:
        q = _normalize_query(query)
        if not q or len(q) < 2:
            return None
        # Respect Nominatim rate politeness
        elapsed = time.monotonic() - self._last_nominatim_ts
        if elapsed < 0.35:
            time.sleep(0.35 - elapsed)
        headers = {"User-Agent": "WenlanZhiXi-LanOCR/1.0 (academic-ocr-map)"}
        try:
            self._last_nominatim_ts = time.monotonic()
            url = (
                "https://nominatim.openstreetmap.org/search?"
                + urllib.parse.urlencode({"q": q, "format": "json", "limit": 1, "accept-language": "zh-CN,en"})
            )
            resp = httpx.get(url, headers=headers, timeout=3.5)
            if resp.status_code == 200:
                arr = resp.json()
                if isinstance(arr, list) and arr:
                    top = arr[0]
                    lat, lng = float(top["lat"]), float(top["lon"])
                    if _is_valid_coord(lat, lng):
                        disp = str(top.get("display_name") or q)
                        parts = [p.strip() for p in disp.split(",") if p.strip()]
                        return {
                            "lat": round(lat, 6),
                            "lng": round(lng, 6),
                            "modern_name": ", ".join(parts[:3])[:80],
                            "country": parts[-1][:40] if parts else "",
                            "admin_level": str(top.get("type") or "地点")[:24],
                            "source": "OSM地理编码",
                        }
        except Exception as exc:
            logger.debug("Nominatim lookup skipped for %r: %s", q, exc)

        try:
            url2 = "https://photon.komoot.io/api/?" + urllib.parse.urlencode({"q": q, "limit": 1})
            resp2 = httpx.get(url2, headers=headers, timeout=3.5)
            if resp2.status_code == 200:
                feats = (resp2.json() or {}).get("features") or []
                if feats:
                    coords = (feats[0].get("geometry") or {}).get("coordinates") or []
                    props = feats[0].get("properties") or {}
                    if len(coords) >= 2 and _is_valid_coord(coords[1], coords[0]):
                        name_parts = [
                            str(props.get(k) or "").strip()
                            for k in ("country", "state", "city", "name")
                            if props.get(k)
                        ]
                        modern = " ".join(dict.fromkeys(name_parts))[:80] or q
                        return {
                            "lat": round(float(coords[1]), 6),
                            "lng": round(float(coords[0]), 6),
                            "modern_name": modern,
                            "country": str(props.get("country") or "")[:40],
                            "admin_level": str(props.get("osm_value") or "地点")[:24],
                            "source": "OSM地理编码",
                        }
        except Exception as exc:
            logger.debug("Photon lookup skipped for %r: %s", q, exc)
        return None

    def geocode(
        self,
        name: str,
        modern_query: str = "",
        fallback_lat: Any = None,
        fallback_lng: Any = None,
        allow_online: bool = True,
    ) -> dict[str, Any] | None:
        """Resolve a place name to authoritative WGS-84 coordinates + provenance label."""
        raw_name = (name or "").strip()
        mq = (modern_query or "").strip()
        if not raw_name and not mq:
            return None

        # 1. Instant offline authoritative gazetteer check
        gz = self.lookup_gazetteer(raw_name, mq)
        if gz:
            return {
                "lat": gz["lat"],
                "lng": gz["lng"],
                "modern_name": gz["modern_name"],
                "country": gz["country"],
                "admin_level": gz["admin_level"],
                "source": "权威地理库",
            }

        # 2. Persistent SQLite geo_cache lookup
        cache_keys = [k for k in {_normalize_query(mq).lower(), _normalize_query(raw_name).lower()} if k]
        for ck in cache_keys:
            cached = db.get_geo_cache(ck)
            if cached and _is_valid_coord(cached.get("lat"), cached.get("lng")):
                return cached

        # 3. Live online Nominatim / Photon lookup when reachable
        if allow_online:
            for q_try in [x for x in (mq, raw_name) if x]:
                online = self._query_online_geocoder(q_try)
                if online:
                    for ck in cache_keys:
                        db.set_geo_cache(ck, raw_name or mq, online)
                    return online

        # 4. Bounded LLM fallback coordinates ONLY when neither gazetteer nor online resolved
        if _is_valid_coord(fallback_lat, fallback_lng):
            return {
                "lat": round(float(fallback_lat), 6),
                "lng": round(float(fallback_lng), 6),
                "modern_name": mq or raw_name,
                "country": "",
                "admin_level": "地点",
                "source": "模型推断定位",
            }
        return None


geo_service = GeoService()
