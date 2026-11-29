"""Answers to common questions, in English and Kinyarwanda, for the help chat.

Matching is simple keyword scoring, so it works with no AI key and no cost. If Gemini is configured and no FAQ
entry matches well, Gemini may answer, but only from this FAQ text (it is told not to invent rules).
The Kinyarwanda text should be checked by a fluent speaker before the pilot.
"""
import re

FAQ = [
    {"id": "what", "keys": ["what is", "amatashield", "ni iki", "ikora iki", "about"],
     "en": "AmataShield keeps one shared, time-stamped record of a milk deal: litres and price, the lactometer check at "
           "pickup and on arrival, who accepted, the trip time, and who reported and confirmed payment. It is a record, not a "
           "guarantee: it does not hold money and does not certify that milk is safe.",
     "rw": "AmataShield ibika inyandiko imwe isangiwe y'isoko ry'amata: litiro n'igiciro, igipimo cya lactometer igihe "
           "amata afashwe n'igihe agezeyo, uwemeye, igihe urugendo rwamaze, n'uwatangaje ko yishyuye n'uwemeje ko yishyuwe. "
           "Ni inyandiko, si ingwate: ntibika amafaranga kandi ntiyemeza ko amata ari mazima."},
    {"id": "pay", "keys": ["pay", "paid", "payment", "money", "momo", "kwishyura", "amafaranga", "ishyur", "bank"],
     "en": "AmataShield never moves money. After the buyer accepts the milk, the buyer pays the seller directly (MoMo or bank) "
           "and presses 'report payment' with the reference. The seller checks their own balance and presses 'confirm'. "
           "If the seller rejects the payment, a payment dispute opens.",
     "rw": "AmataShield ntijya yohereza amafaranga. Umuguzi amaze kwemera amata, yishyura umugurisha ubwe (MoMo cyangwa banki) "
           "agakanda 'tangaza ko nishyuye' ashyiramo nimero y'iyishyurwa. Umugurisha areba konti ye akabona gukanda 'emeza'. "
           "Iyo umugurisha ahakanye ko yishyuwe, hafungurwa impaka z'iyishyurwa."},
    {"id": "booking", "keys": ["book", "booking", "confirm", "expire", "60", "seconds", "gutumiza", "itumiza", "rangiye", "isegonda", "vanished"],
     "en": "When you book milk (or offer milk to a buyer request), the other person must confirm within a short time "
           "(60 seconds unless the server is set differently). If they do not, the booking expires and the litres go back "
           "to the listing. You may book part of a listing: for example 60 L of a 100 L request; the other 40 L stay open.",
     "rw": "Iyo utumije amata (cyangwa uhaye amata umuguzi wayasabye), undi muntu agomba kwemeza mu gihe gito "
           "(amasegonda 60 keretse seriveri ishyizweho ukundi). Iyo atabikoze, itumiza rirarangira litiro zigasubira ku itangazo. "
           "Ushobora gutumiza igice: urugero litiro 60 kuri 100 zasabwe; izindi 40 zigakomeza kuboneka."},
    {"id": "sell_after_booking", "keys": ["sell", "elsewhere", "booked", "after", "gucuruza", "ahandi", "kugurisha", "fake"],
     "en": "After a booking is confirmed, the seller must not sell that milk to someone else. A buyer who expects milk "
           "and does not get it can report it. Posting fake things leads to a temporary restriction; doing it 3 times leads "
           "to a permanent ban.",
     "rw": "Itumiza rimaze kwemezwa, umugurisha ntagomba kugurisha ayo mata undi muntu. Umuguzi wari utegereje amata ntayabone "
           "ashobora kubitangaza. Gutangaza ibinyoma bihanishwa guhagarikwa by'igihe gito; kubikora inshuro 3 bihanishwa "
           "gufungirwa burundu."},
    {"id": "reject", "keys": ["reject", "rejected", "quality", "lactometer", "sour", "reading", "kwanga", "ubuziranenge", "igipimo"],
     "en": "The buyer repeats the lactometer check on arrival with a photo and the reading. AmataShield compares readings "
           "only with the range the two of you agreed; it is not a safety certificate. If the buyer rejects the milk, a "
           "dispute opens where both sides see all photos and readings.",
     "rw": "Umuguzi asubiramo igipimo cya lactometer amata ageze, afotora kandi yandika igipimo. AmataShield igereranya "
           "ibipimo n'urugero mwembi mwumvikanyeho gusa; si icyemezo cy'ubuziranenge. Umuguzi yanze amata, hafungurwa "
           "impaka aho buri ruhande rubona amafoto n'ibipimo byose."},
    {"id": "password", "keys": ["password", "forgot", "reset", "ijambo", "banga", "nibagiwe", "code", "otp"],
     "en": "On the login page press 'Forgot password?'. Choose email (if your account has an email) or WhatsApp. "
           "With WhatsApp, the support team sends a 6-digit code from the official AmataShield number. Enter the code "
           "and a new password. Never share the code with anyone.",
     "rw": "Ku rupapuro rwo kwinjira kanda 'Wibagiwe ijambo ry'ibanga?'. Hitamo imeyili (niba konti yawe ifite imeyili) "
           "cyangwa WhatsApp. Kuri WhatsApp, itsinda ry'ubufasha rikoherereza kode y'imibare 6 rikoresheje nimero "
           "yemewe ya AmataShield. Andika kode n'ijambo ry'ibanga rishya. Ntuzigere uha undi muntu iyo kode."},
    {"id": "driver", "keys": ["driver", "rider", "job", "wage", "transport", "umushoferi", "akazi", "umushahara", "gutwara"],
     "en": "Drivers find jobs in the Jobs tab and apply with their own wage. The buyer or seller chooses a driver and the "
           "driver accepts. The wage is paid after the buyer accepts the delivery, using the same report-and-confirm steps.",
     "rw": "Abashoferi babona akazi mu gice 'Akazi' bagasaba bavuga umushahara bifuza. Umuguzi cyangwa umugurisha ahitamo "
           "umushoferi, umushoferi akemera. Umushahara wishyurwa umuguzi amaze kwemera amata, hakoreshejwe intambwe zimwe "
           "zo gutangaza no kwemeza."},
    {"id": "verify", "keys": ["verified", "verify", "badge", "id", "document", "passport", "licence", "kwemezwa", "emezwa", "indangamuntu", "icyangombwa"],
     "en": "To get the Verified badge, upload a document in 'Me > Verification'. Personal users: national ID, passport, "
           "driving licence or another ID document with its number. Companies and cooperatives: a document showing they "
           "operate legally. A staff member checks it. The badge is not a guarantee of honesty.",
     "rw": "Kugira ngo ubone ikimenyetso 'Yemejwe', ohereza icyangombwa muri 'Njye > Kwemezwa'. Abantu ku giti cyabo: "
           "indangamuntu, pasiporo, uruhushya rwo gutwara cyangwa ikindi cyangombwa kiranga umuntu n'inomero yacyo. "
           "Ibigo n'amakoperative: icyangombwa kigaragaza ko bikora byemewe n'amategeko. Umukozi aragisuzuma. "
           "Icyo kimenyetso si ingwate y'ubunyangamugayo."},
    {"id": "delete", "keys": ["delete", "deactivate", "close", "account", "gusiba", "guhagarika", "konti"],
     "en": "In 'Me > Settings' you can deactivate your account (log in again any time to reactivate it) or delete it. "
           "Deleting needs no open deals. Account details are deleted 3 months after closing; deal records and evidence "
           "are kept for 1 year because the other people in your deals may need them.",
     "rw": "Muri 'Njye > Igenamiterere' ushobora guhagarika konti yawe (wongera kwinjira igihe icyo ari cyo cyose ikongera "
           "gukora) cyangwa ukayisiba. Kuyisiba bisaba ko nta sezerano rifunguye ufite. Amakuru ya konti asibwa nyuma "
           "y'amezi 3; inyandiko z'amasezerano n'ibimenyetso bibikwa umwaka 1 kuko abo mwakoranye bashobora kubikenera."},
    {"id": "suspended", "keys": ["suspended", "banned", "blocked", "appeal", "innocent", "guhagarikwa", "gufungirwa", "kujurira"],
     "en": "If your account is suspended or banned, the login page tells you which document was not followed (Terms, "
           "Code of Conduct or your role agreement). Read it again. If you think you are innocent, send an appeal from the "
           "login page. A person who did not make the first decision reviews it.",
     "rw": "Iyo konti yawe yahagaritswe cyangwa yafungiwe, urupapuro rwo kwinjira rukubwira inyandiko itubahirijwe "
           "(Amategeko yo gukoresha, Imyitwarire, cyangwa amasezerano y'uruhare rwawe). Yisome bundi bushya. Niba wumva "
           "urengana, ohereza ubujurire uhereye ku rupapuro rwo kwinjira. Umuntu utarafashe icyemezo cya mbere arabusuzuma."},
    {"id": "free", "keys": ["free", "cost", "price", "subscription", "plan", "ubuntu", "kwiyandikisha", "ifatabuguzi", "fee"],
     "en": "AmataShield is free during the pilot. Optional pilot subscriptions may be offered: you pay by MoMo or bank, "
           "upload the proof of payment, and a staff member accepts it. No card or PIN is ever asked.",
     "rw": "AmataShield ni ubuntu mu gihe cy'igerageza. Hashobora gutangwa ifatabuguzi ry'igerageza ku bushake: wishyura "
           "kuri MoMo cyangwa banki, ugashyiraho gihamya y'uko wishyuye, umukozi akabyemeza. Nta karita cyangwa PIN "
           "bizigera bisabwa."},
    {"id": "privacy", "keys": ["privacy", "data", "phone", "who see", "cookie", "ibanga", "amakuru", "telefoni"],
     "en": "People in your deal see your name, district, phone and the deal's evidence; a driver sees your phone only "
           "after accepting the job. AmataShield uses one essential login cookie and saves your language and theme in the "
           "browser. No advertising or tracking. Read the Privacy Policy for details.",
     "rw": "Abo muri mu isezerano rimwe babona izina ryawe, akarere, telefoni n'ibimenyetso by'iryo sezerano; umushoferi "
           "abona telefoni yawe amaze kwemera akazi gusa. AmataShield ikoresha kuki imwe y'ingenzi yo kwinjira kandi "
           "ibika ururimi n'isura wahisemo muri mushakisha. Nta kwamamaza cyangwa gukurikirana. Soma Politiki y'ibanga."},
    {"id": "report", "keys": ["report", "scam", "fraud", "fake user", "kurega", "uburiganya", "ubwambuzi"],
     "en": "Open the person's profile or the deal and press 'Report'. Choose the reason (fake user, scam, fake listing, "
           "booked milk sold elsewhere, harassment) and describe what happened. The team reviews every report.",
     "rw": "Fungura umwirondoro w'uwo muntu cyangwa isezerano ukande 'Tanga ikirego'. Hitamo impamvu (umukoresha "
           "w'ikinyoma, uburiganya, itangazo ry'ikinyoma, amata yatumijwe agurishwa ahandi, kubangamira) usobanure "
           "uko byagenze. Itsinda risuzuma buri kirego."},
    {"id": "follow", "keys": ["follow", "notification", "notify", "gukurikira", "imenyesha", "ubutumwa"],
     "en": "Open someone's profile and press 'Follow'. You get a notification when they post milk for sale or a buy request. "
           "Notifications appear in the app (bell icon) and by email if you confirmed your email.",
     "rw": "Fungura umwirondoro w'umuntu ukande 'Kurikira'. Uzajya ubona imenyesha igihe ashyizeho amata yo kugurisha "
           "cyangwa ubusabe bwo kugura. Amamenyesha agaragara muri porogaramu (ku nzogera) no kuri imeyili niba "
           "wemeje imeyili yawe."},
    {"id": "export", "keys": ["export", "pdf", "png", "print", "download", "invoice", "kumanura", "gucapa"],
     "en": "Open a deal and press 'Export' to download it as a PDF or a PNG picture. It is a copy of the record, not a tax invoice.",
     "rw": "Fungura isezerano ukande 'Kumanura' kugira ngo urikure nka PDF cyangwa ifoto ya PNG. Ni kopi y'inyandiko, si fagitire y'imisoro."},
    {"id": "sms", "keys": ["sms", "ussd", "offline", "internet", "basic phone", "telefoni isanzwe", "murandasi"],
     "en": "AmataShield needs an internet connection. SMS and USSD are being studied for a later version.",
     "rw": "AmataShield ikenera murandasi. SMS na USSD birimo kwigwa ngo bizaze mu verisiyo izakurikira."},
]

FALLBACK = {
    "en": "I am not sure about that. Try asking about payments, bookings, quality checks, passwords, verification, "
          "drivers, or your account. You can also send a message to the team in 'Help > Feedback'.",
    "rw": "Ntabwo mbizi neza. Gerageza kubaza ku kwishyura, gutumiza, igipimo cy'ubuziranenge, ijambo ry'ibanga, kwemezwa, "
          "abashoferi cyangwa konti yawe. Ushobora no kohereza ubutumwa ku itsinda muri 'Ubufasha > Ibitekerezo'.",
}


def _words(text):
    return set(re.findall(r"[a-z0-9']+", text.lower()))


def best_match(question):
    q = question.lower()
    words = _words(q)
    best, score = None, 0
    for item in FAQ:
        s = 0
        for k in item["keys"]:
            if " " in k:
                s += 2 if k in q else 0
            elif k in words:
                s += 2
            elif len(k) >= 5 and k in q:
                s += 1
        if s > score:
            best, score = item, s
    return best, score


def suggestions(lang):
    pick = ["pay", "booking", "password", "verify"]
    labels = {"en": {"pay": "How do I get paid?", "booking": "Why did my booking expire?", "password": "I forgot my password",
                     "verify": "How do I get verified?"},
              "rw": {"pay": "Nishyurwa nte?", "booking": "Kuki itumiza ryanjye ryarangiye?", "password": "Nibagiwe ijambo ry'ibanga",
                     "verify": "Nemezwa nte?"}}
    return [labels[lang][p] for p in pick]
