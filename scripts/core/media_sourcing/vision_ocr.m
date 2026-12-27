#import <Foundation/Foundation.h>
#import <Vision/Vision.h>
#import <AppKit/AppKit.h>

int main(int argc, const char * argv[]) {
    @autoreleasepool {
        if (argc < 2) {
            fprintf(stderr, "Usage: vision_ocr <image_path>\n");
            return 1;
        }
        NSString *path = [NSString stringWithUTF8String:argv[1]];
        NSImage *nsImg = [[NSImage alloc] initWithContentsOfFile:path];
        if (!nsImg) {
            fprintf(stderr, "ERR_LOAD_IMAGE\n");
            return 2;
        }
        CGImageRef cgImg = [nsImg CGImageForProposedRect:NULL context:nil hints:nil];
        if (!cgImg) {
            fprintf(stderr, "ERR_CGIMAGE\n");
            return 2;
        }
        VNRecognizeTextRequest *req = [[VNRecognizeTextRequest alloc] init];
        req.recognitionLevel = VNRequestTextRecognitionLevelAccurate;
        req.usesLanguageCorrection = NO;

        VNImageRequestHandler *handler = [[VNImageRequestHandler alloc] initWithCGImage:cgImg options:@{}];
        NSError *err = nil;
        [handler performRequests:@[req] error:&err];
        if (err) {
            fprintf(stderr, "ERR_OCR: %s\n", [[err localizedDescription] UTF8String]);
            return 3;
        }
        NSMutableArray<NSString *> *lines = [NSMutableArray array];
        for (VNRecognizedTextObservation *obs in req.results) {
            VNRecognizedText *top = [[obs topCandidates:1] firstObject];
            if (top && top.string.length > 0) {
                [lines addObject:top.string];
            }
        }
        NSData *jsonData = [NSJSONSerialization dataWithJSONObject:lines options:0 error:nil];
        if (jsonData) {
            NSString *out = [[NSString alloc] initWithData:jsonData encoding:NSUTF8StringEncoding];
            printf("%s\n", [out UTF8String]);
        }
    }
    return 0;
}
