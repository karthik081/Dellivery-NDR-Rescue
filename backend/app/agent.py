import re
from datetime import date, timedelta

TEMPLATES={
 'en': {'start':'Hello {name}. We could not complete delivery of your {brand} order. What would help us deliver it? You can choose a new slot, correct the address, or switch COD to prepaid.', 'slot':'Which day works: today, tomorrow, or within 3 days? Please choose morning, afternoon, or evening.', 'confirm':'Thanks. I have recorded your request: {summary}.', 'refuse':'Understood. I will close this conversation and share the status with our delivery team.','stop':'You are opted out. We will not send further messages.','abuse':'I’m sorry this has been frustrating. I’ll close this chat and pass it to our support team.'},
 'hinglish': {'start':'Namaste {name}! Aapka {brand} order deliver nahi ho paya. Aap naya delivery slot, address correction, ya COD se prepaid switch choose kar sakte hain. Kya help chahiye?', 'slot':'Kaunsa din theek rahega: aaj, kal, ya agle 3 din mein? Slot: morning, afternoon, evening.', 'confirm':'Theek hai. Aapki request record kar di: {summary}.','refuse':'Samajh gaya. Main conversation close karke delivery team ko update kar raha hoon.','stop':'Aap opt out ho gaye hain. Ab hum message nahi bhejenge.','abuse':'Sorry aapko pareshani hui. Main chat close karke support team ko bhej raha hoon.'},
 'hi': {'start':'नमस्ते {name}! आपका {brand} ऑर्डर डिलीवर नहीं हो पाया। आप नया स्लॉट, पता सुधार या COD से prepaid चुन सकते हैं। आपको किसमें मदद चाहिए?', 'slot':'कौन-सा दिन ठीक रहेगा: आज, कल या अगले 3 दिनों में? समय: सुबह, दोपहर या शाम।','confirm':'धन्यवाद। आपकी रिक्वेस्ट दर्ज कर दी गई है: {summary।}','refuse':'ठीक है। मैं बातचीत बंद करके डिलीवरी टीम को जानकारी दे रहा हूँ।','stop':'आपने संदेश बंद करने का अनुरोध किया है। अब हम आपको संदेश नहीं भेजेंगे।','abuse':'आपकी परेशानी के लिए खेद है। मैं चैट बंद करके सहायता टीम को भेज रहा हूँ।'},
 'ta': {'start':'வணக்கம் {name}! உங்கள் {brand} ஆர்டரை வழங்க முடியவில்லை. புதிய நேரம், முகவரி திருத்தம் அல்லது COD-இலிருந்து prepaid மாற்றம் ஆகியவற்றில் எது உதவும்?', 'slot':'எந்த நாள் வசதியாக இருக்கும்: இன்று, நாளை அல்லது அடுத்த 3 நாட்களில்? காலை, மதியம் அல்லது மாலை என்பதைத் தேர்வு செய்யவும்.','confirm':'நன்றி. உங்கள் கோரிக்கை பதிவு செய்யப்பட்டது: {summary}.','refuse':'சரி. உரையாடலை முடித்து விநியோகக் குழுவுக்கு தெரிவிக்கிறேன்.','stop':'நீங்கள் விலகியுள்ளீர்கள். இனி உங்களுக்கு செய்தி அனுப்பமாட்டோம்.','abuse':'உங்கள் சிரமத்திற்கு வருந்துகிறோம். உரையாடலை முடித்து உதவிக் குழுவுக்கு அனுப்புகிறேன்.'}}

def detect_language(text, fallback='en'):
    if re.search(r'[\u0B80-\u0BFF]',text): return 'ta'
    if re.search(r'[\u0900-\u097F]',text): return 'hi'
    low=text.lower()
    if any(x in low for x in ['bhai','kal','haan','ghar','nahi','parso','kar do']): return 'hinglish'
    return fallback if fallback in TEMPLATES else 'en'

def mask_pii(text):
    text=re.sub(r'\b[6-9]\d{9}\b','[PHONE]',text)
    text=re.sub(r'\b\d{6}\b','[PINCODE]',text)
    text=re.sub(r'\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b','[EMAIL]',text,flags=re.I)
    return text

def classify(text):
    s=text.lower().strip()
    if s in {'stop','unsubscribe','வெளியேறு'} or 'stop' in s: return 'opt_out'
    if any(w in s for w in ['never ordered','did not order','not ordered','i refuse','cancel','வேண்டாம்','नहीं चाहिए']): return 'rto'
    if any(w in s for w in ['abuse','idiot','stupid','போடா']): return 'abuse'
    if any(w in s for w in ['prepaid','pay online','online payment','ऑनलाइन','பணம் ஆன்லைன்']): return 'payment_mode'
    if any(w in s for w in ['address','pincode','pin code','landmark','flat','house','पता','முகவரி']): return 'address'
    if any(w in s for w in ['morning','afternoon','evening','tomorrow','today','kal','parso','सुबह','शाम','காலை','மாலை']): return 'reattempt'
    if any(w in s for w in ['yes','correct','haan','हाँ','சரி','ஆம்','ok','okay']): return 'confirm'
    return 'clarify'

def initial_message(shipment):
    c=shipment.get('customer') or {}; lang=c.get('preferred_language') or 'en'
    if lang not in TEMPLATES: lang='en'
    return TEMPLATES[lang]['start'].format(name=c.get('name') or 'there',brand=shipment.get('brand') or 'your')

def next_step(text, lang):
    action=classify(text)
    t=TEMPLATES.get(lang,TEMPLATES['en'])
    if action=='opt_out': return action,t['stop']
    if action=='abuse': return action,t['abuse']
    if action=='rto': return action,t['refuse']
    if action=='reattempt': return action,t['slot']
    if action=='address': return action, 'Please share house/flat and street, landmark, city and 6-digit pincode.'
    if action=='payment_mode': return action, 'I can request a secure prepaid payment link. Please confirm that you want to switch to prepaid.'
    if action=='confirm': return action, 'Thank you. I will verify and update the delivery request.'
    return 'clarify',t['slot']
